"""
Public portfolio page (no login needed), the owner's share settings,
and the logged-in home-page portfolio preview.

The URL uses the random public_slug (e.g. asha-rao-3f9c2a), never the user
ID, so portfolios cannot be guessed by counting. Private ones return 404,
whatever template is chosen.
"""
import re

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

import segno

from app import db
from app.forms import ShareForm
from app.models import Profile
from app.portfolio.themes import (
    PORTFOLIO_THEMES, build_portfolio, get_portfolio_theme,
)
from app.utils import valid_hex_color

bp = Blueprint("portfolio", __name__)


def _portfolio_context(user, theme_key=None, accent=None, placeholder=False,
                       include_cert_files=True):
    """
    Shared context for every portfolio template: the gathered data plus the
    validated theme key and accent colour (never raw user input in a path).
    placeholder=True only fills EMPTY sections with sample text (home preview).
    """
    profile = user.profile
    key, theme = get_portfolio_theme(
        theme_key if theme_key is not None else profile.portfolio_template)
    accent_color = ""
    if theme.get("uses_accent"):
        accent_color = (valid_hex_color(accent)
                        or valid_hex_color(profile.portfolio_accent)
                        or theme.get("accent_default", ""))
    context = build_portfolio(user, placeholder=placeholder,
                              include_cert_files=include_cert_files)
    context.update({
        "theme_key": key,
        "theme": theme,
        "theme_css": theme["css"],
        "accent": accent_color,
    })
    return context


def portfolio_html(user, theme_key=None, accent=None, placeholder=False,
                   include_cert_files=True,
                   inject_top="", inject_before_body=""):
    """
    Render a full portfolio page to an HTML string. Used by the public route
    and by the logged-in home page (/home). inject_top is extra markup placed
    right after the <body> tag (the app navigation bar); inject_before_body
    goes just before </body> (the floating Share button).
    """
    context = _portfolio_context(user, theme_key=theme_key, accent=accent,
                                 placeholder=placeholder,
                                 include_cert_files=include_cert_files)
    html = render_template(context["theme"]["template"], user=user, **context)
    if inject_top:
        html = re.sub(r"(<body[^>]*>)",
                      lambda m: m.group(1) + inject_top, html, count=1)
    if inject_before_body:
        html = html.replace("</body>", inject_before_body + "</body>", 1)
    return html


@bp.route("/portfolio/<slug>")
def public(slug):
    profile = Profile.query.filter_by(public_slug=slug).first()
    if profile is None or not profile.is_public:
        abort(404)  # private and missing look the same to visitors
    # Public visitors never see uploaded certificate files (private to owner).
    return portfolio_html(profile.user, include_cert_files=False)


@bp.route("/share/preview/<theme_key>")
@login_required
def share_preview(theme_key):
    """
    Live miniature preview for the share-page gallery. Renders the logged-in
    student's OWN data with the chosen theme, even while the portfolio is
    private. Unknown keys fall back to the default theme.
    """
    context = _portfolio_context(current_user, theme_key=theme_key)
    return render_template(context["theme"]["template"], user=current_user, **context)


@bp.route("/share/template", methods=["POST"])
@login_required
def save_template():
    """'Use this template': save the portfolio theme and accent on the profile."""
    theme_key, theme = get_portfolio_theme(request.form.get("theme"))
    profile = current_user.profile
    profile.portfolio_template = theme_key
    profile.portfolio_accent = (valid_hex_color(request.form.get("accent"))
                                if theme.get("uses_accent") else "")
    db.session.commit()
    flash("Your portfolio template was saved.", "success")
    return redirect(url_for("main.dashboard", _anchor="share"))


def share_context(user):
    """
    Everything the dashboard 'Share' section needs: the visibility form,
    public link, QR code and template gallery data. This used to be the
    standalone /share page; it now lives on the dashboard.
    """
    profile = user.profile
    link = url_for("portfolio.public", slug=profile.public_slug, _external=True)
    # segno builds the QR code as an inline SVG: no image files, works offline.
    qr_svg = segno.make(link, error="m").svg_inline(scale=6, dark="#0f172a", light="#ffffff")
    theme = PORTFOLIO_THEMES.get(profile.portfolio_template, {})
    accent = (valid_hex_color(profile.portfolio_accent)
              or theme.get("accent_default") or "#2F5D4C")
    return {
        "form": ShareForm(obj=profile),
        "profile": profile,
        "link": link,
        "qr_svg": qr_svg,
        "themes": PORTFOLIO_THEMES,
        "saved_theme": profile.portfolio_template,
        "saved_accent": profile.portfolio_accent,
        "accent": accent,
    }


@bp.route("/share", methods=["POST"])
@login_required
def share():
    """
    Visibility toggle only. The share page itself was removed — link, QR code
    and template gallery now live on the dashboard (#share section), so every
    POST redirects there.
    """
    profile = current_user.profile
    form = ShareForm(obj=profile)
    if form.validate_on_submit():
        profile.is_public = form.is_public.data
        db.session.commit()
        flash("Your portfolio is now " + ("public." if profile.is_public else "private."), "success")
    return redirect(url_for("main.dashboard", _anchor="share"))
