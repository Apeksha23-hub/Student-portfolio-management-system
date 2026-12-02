"""Public home page, the dashboard, and error pages."""
from flask import Blueprint, render_template, url_for
from flask_login import current_user, login_required

from app.portfolio.routes import portfolio_html, share_context
from app.utils import profile_completeness

bp = Blueprint("main", __name__)


def _portfolio_is_empty(user):
    """
    True only when the student has entered NO details at all (fresh account).
    Used to decide whether the home-page portfolio shows placeholder text.
    """
    p = user.profile
    if any([p.headline, p.bio, p.summary, p.location, p.phone,
            p.linkedin, p.github, p.website, p.photo_path]):
        return False
    return not any([
        user.education.count(), user.skills.count(), user.projects.count(),
        user.internships.count(), user.certifications.count(),
        user.achievements.count(), user.extracurriculars.count(),
    ])


@bp.route("/")
def home():
    # The public website home page is the same for everyone: guests and
    # logged-in students alike see the marketing page with login/register.
    return render_template("home.html")


@bp.route("/home")
@login_required
def home_portfolio():
    """
    The student's own home page: their saved portfolio theme with placeholder
    text while the profile is still empty, an app navigation bar on top and a
    floating Share button. Never public — it always shows the owner's data.
    """
    placeholder = _portfolio_is_empty(current_user)
    nav_bar = render_template("portfolio/_user_nav.html")
    share_button = render_template(
        "portfolio/_share_fab.html",
        url=url_for("main.dashboard", _anchor="share"),
    )
    return portfolio_html(current_user, placeholder=placeholder,
                          inject_top=nav_bar, inject_before_body=share_button)


@bp.route("/dashboard")
@login_required
def dashboard():
    # Number of saved entries in each profile section.
    from app.profile.routes import MODULES

    counts = [
        (name, module["title"], getattr(current_user, module["relation"]).count())
        for name, module in MODULES.items()
    ]
    percent, missing = profile_completeness(current_user)
    # Share section: visibility toggle, link, QR code and template gallery
    # (moved here from the old standalone /share page).
    share = share_context(current_user)
    return render_template("dashboard.html", counts=counts, percent=percent,
                           missing=missing, **share)


@bp.app_errorhandler(403)
def forbidden(error):
    return render_template(
        "error.html", code=403, title="Not allowed",
        message="You can only view or change your own records.",
    ), 403


@bp.app_errorhandler(404)
def not_found(error):
    return render_template(
        "error.html", code=404, title="Page not found",
        message="The page you are looking for does not exist or is private.",
    ), 404


@bp.app_errorhandler(413)
def too_large(error):
    return render_template(
        "error.html", code=413, title="File too large",
        message="Uploads must be 2 MB or smaller.",
    ), 413
