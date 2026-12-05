"""Register, login (password + Google OAuth) and logout."""
import secrets
from urllib.parse import urlencode, urlsplit

import requests
from flask import (Blueprint, current_app, flash, redirect, render_template,
                   request, session, url_for)
from flask_login import current_user, login_required, login_user, logout_user

from app import db
from app.forms import LoginForm, RegisterForm
from app.models import Profile, User
from app.utils import generate_unique_slug

bp = Blueprint("auth", __name__)

# Google OAuth 2.0 endpoints (authorization code flow).
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
GOOGLE_SCOPES = "openid email profile"


def _is_safe_next(target):
    """Only allow redirects to pages on this site (prevents open redirects)."""
    if not target:
        return False
    parts = urlsplit(target)
    return not parts.scheme and not parts.netloc and target.startswith("/")


@bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("main.home_portfolio"))

    form = RegisterForm()
    if form.validate_on_submit():
        user = User(name=form.name.data.strip(), email=form.email.data.strip().lower())
        user.set_password(form.password.data)
        # Every user gets an empty, private profile with a random public slug.
        user.profile = Profile(public_slug=generate_unique_slug(user.name), is_public=False)
        db.session.add(user)
        db.session.commit()
        flash("Account created. Please log in.", "success")
        return redirect(url_for("auth.login"))
    return render_template("auth/register.html", form=form)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.home_portfolio"))

    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data.strip().lower()).first()
        # Same message for wrong email or wrong password (don't leak which).
        if user is None or not user.check_password(form.password.data):
            flash("Invalid email or password.", "danger")
        else:
            login_user(user, remember=form.remember.data)
            flash(f"Welcome back, {user.name}!", "success")
            next_page = request.args.get("next")
            return redirect(next_page if _is_safe_next(next_page) else url_for("main.home_portfolio"))
    return render_template("auth/login.html", form=form)


# ---------------------------------------------------------------------------
# Google sign-in (OAuth 2.0 authorization code flow)
#
# /auth/google         -> redirect to Google's consent screen
# /auth/google/callback-> exchange code for tokens, then sign the user in
#
# The button only appears when GOOGLE_CLIENT_ID + GOOGLE_CLIENT_SECRET are
# set in .env. State is stored in the session to block CSRF on the callback.
# ---------------------------------------------------------------------------

def _google_redirect_uri():
    """Must match the redirect URI registered in Google Cloud Console."""
    return (current_app.config.get("GOOGLE_REDIRECT_URI")
            or url_for("auth.google_callback", _external=True))


def _fetch_google_user(code):
    """
    Exchange the one-time auth code for an access token, then fetch the
    Google profile (sub, email, name). Raises on any network/API error.
    """
    token_resp = requests.post(GOOGLE_TOKEN_URL, data={
        "code": code,
        "client_id": current_app.config["GOOGLE_CLIENT_ID"],
        "client_secret": current_app.config["GOOGLE_CLIENT_SECRET"],
        "redirect_uri": _google_redirect_uri(),
        "grant_type": "authorization_code",
    }, timeout=15)
    token_resp.raise_for_status()
    access_token = token_resp.json().get("access_token")
    if not access_token:
        raise ValueError("Google returned no access token")

    info_resp = requests.get(
        GOOGLE_USERINFO_URL,
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=15,
    )
    info_resp.raise_for_status()
    return info_resp.json()


@bp.route("/google")
def google_login():
    """Step 1: send the browser to Google's consent screen."""
    client_id = current_app.config.get("GOOGLE_CLIENT_ID")
    client_secret = current_app.config.get("GOOGLE_CLIENT_SECRET")
    if not (client_id and client_secret):
        flash("Google sign-in is not configured on this server yet.", "info")
        return redirect(url_for("auth.login"))

    state = secrets.token_urlsafe(16)
    session["google_oauth_state"] = state
    # Remember where to go after sign-in (only same-site paths).
    next_page = request.args.get("next")
    session["google_next"] = next_page if _is_safe_next(next_page) else ""

    params = {
        "client_id": client_id,
        "redirect_uri": _google_redirect_uri(),
        "response_type": "code",
        "scope": GOOGLE_SCOPES,
        "state": state,
        "prompt": "select_account",
    }
    return redirect(GOOGLE_AUTH_URL + "?" + urlencode(params))


@bp.route("/google/callback")
def google_callback():
    """Step 2: verify state, get the Google profile, sign in or create user."""
    if request.args.get("error"):
        flash("Google sign-in was cancelled.", "info")
        return redirect(url_for("auth.login"))

    # CSRF check: the state Google echoes back must match the session value.
    state = request.args.get("state", "")
    if not state or state != session.pop("google_oauth_state", None):
        flash("Sign-in session expired. Please try again.", "danger")
        return redirect(url_for("auth.login"))

    code = request.args.get("code")
    if not code:
        flash("Google sign-in failed. Please try again.", "danger")
        return redirect(url_for("auth.login"))

    try:
        info = _fetch_google_user(code)
    except Exception:
        flash("Could not reach Google. Please try again.", "danger")
        return redirect(url_for("auth.login"))

    email = (info.get("email") or "").strip().lower()
    # Only trust verified Google emails — otherwise anyone could claim an
    # address they do not own.
    if not email or not info.get("email_verified"):
        flash("Your Google account email is not verified.", "danger")
        return redirect(url_for("auth.login"))

    google_id = info.get("sub") or ""
    name = (info.get("name") or "").strip() or email.split("@")[0]

    user = User.query.filter_by(google_id=google_id).first() if google_id else None
    if user is None:
        user = User.query.filter_by(email=email).first()
        if user is not None and google_id and not user.google_id:
            # Verified Google email proves ownership -> link the account.
            user.google_id = google_id
    if user is None:
        user = User(name=name[:100], email=email, google_id=google_id or None)
        # No usable password: set a random one so password login always fails.
        user.set_password(secrets.token_urlsafe(32))
        user.profile = Profile(public_slug=generate_unique_slug(name), is_public=False)
        db.session.add(user)
    db.session.commit()

    login_user(user)
    flash(f"Welcome, {user.name}!", "success")
    next_page = session.pop("google_next", "")
    return redirect(next_page or url_for("main.home_portfolio"))


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    # POST + CSRF token so another site cannot log the user out with a link.
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("main.home"))
