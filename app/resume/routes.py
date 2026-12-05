"""Resume generator page, live HTML preview, and PDF download."""
from pathlib import Path

from flask import (
    Blueprint, Response, current_app, flash, redirect, render_template,
    request, url_for,
)
from flask_login import current_user, login_required

from app.resume.engine import available_sections, build_resume
from app.resume.pdf import html_to_pdf, weasyprint_available
from app.resume.themes import FEATURED_THEMES, THEMES, get_theme
from app.utils import newest_first, slugify, valid_hex_color

bp = Blueprint("resume", __name__)


def _read_selection():
    """
    Read theme / sections / projects / accent from the query string.
    'customized' is a hidden field: when present, an empty list really
    means "nothing ticked" instead of "use the defaults".
    """
    # No ?theme= means "use my saved default template".
    theme_key, _ = get_theme(request.args.get("theme")
                             or current_user.profile.resume_template)
    if request.args.get("customized"):
        sections = request.args.getlist("sections")
        project_ids = {int(pid) for pid in request.args.getlist("projects") if pid.isdigit()}
    else:
        sections, project_ids = None, None
    accent = valid_hex_color(request.args.get("accent"))
    return theme_key, sections, project_ids, accent


def _render_resume(for_pdf=False, print_mode=False):
    theme_key, sections, project_ids, accent = _read_selection()
    context = build_resume(current_user, theme_key, sections, project_ids,
                           accent=accent or None)
    if context["show_photo"]:
        photo_path = context["profile"].photo_path
        if photo_path.startswith(("http://", "https://")):
            # Cloudinary URL: both the browser and WeasyPrint can load it.
            context["photo_src"] = photo_path
        else:
            photo = Path(current_app.static_folder, *photo_path.split("/"))
            # WeasyPrint reads the photo from disk; the browser loads it over HTTP.
            context["photo_src"] = photo.as_uri() if for_pdf else url_for("static", filename=photo_path)
    return render_template(context["theme"]["template"], print_mode=print_mode, **context)


@bp.route("/")
@login_required
def generator():
    theme_key, sections, project_ids, accent_arg = _read_selection()
    theme = THEMES[theme_key]
    # The generator shows the 4 featured templates. If the current theme is a
    # gallery-only one (saved default or ?theme=), append it so its radio is
    # still rendered and checked.
    gallery_keys = list(FEATURED_THEMES)
    if theme_key not in gallery_keys:
        gallery_keys.append(theme_key)
    projects = newest_first(current_user.projects.all(), "end_date", "start_date")
    # Colour shown in the picker: URL override, else saved choice, else theme default.
    accent = (accent_arg
              or valid_hex_color(current_user.profile.resume_accent)
              or theme.get("accent_default", ""))
    return render_template(
        "resume/generator.html",
        themes=THEMES,
        gallery_keys=gallery_keys,
        theme_key=theme_key,
        section_options=available_sections(current_user, theme_key),
        selected_sections=sections,
        projects=projects,
        selected_projects=project_ids,
        max_projects=theme["max_projects"],
        pdf_engine="WeasyPrint" if weasyprint_available() else "Browser print",
        query=request.query_string.decode(),
        accent=accent,
        uses_accent=bool(theme.get("uses_accent")),
        saved_theme=current_user.profile.resume_template,
        saved_accent=current_user.profile.resume_accent,
    )


@bp.route("/browse")
@login_required
def browse():
    """
    Template browsing page: every registered theme with a live miniature
    preview. Picking one goes back to the generator with ?theme=<key>, where
    the student can still change sections/accent and download the PDF.
    """
    theme_key, _, _, _ = _read_selection()
    return render_template(
        "resume/browse.html",
        themes=THEMES,
        theme_key=theme_key,
        saved_theme=current_user.profile.resume_template,
    )


@bp.route("/preview")
@login_required
def preview():
    """The resume as HTML, shown inside an iframe on the generator page."""
    return _render_resume()


@bp.route("/download")
@login_required
def download():
    filename = f"{slugify(current_user.name, 40).replace('-', '_')}_resume.pdf"
    if weasyprint_available():
        html = _render_resume(for_pdf=True)
        pdf = html_to_pdf(html, base_url=current_app.static_folder)
        return Response(pdf, mimetype="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{filename}"'})
    # Fallback: print-ready page that opens the browser's print dialog.
    return _render_resume(print_mode=True)


@bp.route("/save-template", methods=["POST"])
@login_required
def save_template():
    """
    'Save as my default': stores the chosen resume template and accent colour
    on the profile. Unknown keys and bad colours fall back safely.
    """
    theme_key, _ = get_theme(request.form.get("theme"))
    accent = valid_hex_color(request.form.get("accent"))
    profile = current_user.profile
    profile.resume_template = theme_key
    profile.resume_accent = accent if THEMES[theme_key].get("uses_accent") else ""
    from app import db
    db.session.commit()
    flash("Your default resume template was saved.", "success")
    return redirect(url_for("resume.generator", theme=theme_key))
