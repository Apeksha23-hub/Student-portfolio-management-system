"""
Public portfolio page (no login needed) and the owner's share settings.

The URL uses the random public_slug (e.g. asha-rao-3f9c2a), never the user
ID, so portfolios cannot be guessed by counting. Private ones return 404,
whatever template is chosen.
"""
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


def _portfolio_context(user, theme_key=None, accent=None):
    """
    Shared context for every portfolio template: the gathered data plus the
    validated theme key and accent colour (never raw user input in a path).
    """
    profile = user.profile
    key, theme = get_portfolio_theme(
        theme_key if theme_key is not None else profile.portfolio_template)
    accent_color = ""
    if theme.get("uses_accent"):
        accent_color = (valid_hex_color(accent)
                        or valid_hex_color(profile.portfolio_accent)
                        or theme.get("accent_default", ""))
    context = build_portfolio(user)
    context.update({
        "theme_key": key,
        "theme": theme,
        "theme_css": theme["css"],
        "accent": accent_color,
    })
    return context


@bp.route("/portfolio/<slug>")
def public(slug):
    profile = Profile.query.filter_by(public_slug=slug).first()
    if profile is None or not profile.is_public:
        abort(404)  # private and missing look the same to visitors
    context = _portfolio_context(profile.user)
    return render_template(context["theme"]["template"], user=profile.user, **context)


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
    return redirect(url_for("portfolio.share"))


@bp.route("/share", methods=["GET", "POST"])
@login_required
def share():
    profile = current_user.profile
    form = ShareForm(obj=profile)
    if form.validate_on_submit():
        profile.is_public = form.is_public.data
        db.session.commit()
        flash("Your portfolio is now " + ("public." if profile.is_public else "private."), "success")
        return redirect(url_for("portfolio.share"))

    link = url_for("portfolio.public", slug=profile.public_slug, _external=True)
    # segno builds the QR code as an inline SVG: no image files, works offline.
    qr_svg = segno.make(link, error="m").svg_inline(scale=6, dark="#0f172a", light="#ffffff")
    return render_template(
        "portfolio/share.html",
        form=form, profile=profile, link=link, qr_svg=qr_svg,
        themes=PORTFOLIO_THEMES,
        saved_theme=profile.portfolio_template,
        saved_accent=profile.portfolio_accent,
        accent=(valid_hex_color(profile.portfolio_accent)
                or PORTFOLIO_THEMES.get(profile.portfolio_template, {}).get("accent_default")
                or "#2F5D4C"),
    )
