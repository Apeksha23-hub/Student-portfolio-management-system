"""
Profile modules: the personal profile page plus seven list modules
(education, skills, certifications, projects, internships, achievements,
extracurriculars).

Instead of writing list/add/edit/delete four times for each module, every
module is described once in the MODULES dictionary and the same four
generic views handle all of them.
"""
from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app import db
from app.forms import (
    AchievementForm, CertificationForm, EducationForm, ExtracurricularForm,
    InternshipForm, PersonalProfileForm, ProjectForm, SkillForm,
)
from app.models import (
    Achievement, Certification, Education, Extracurricular, Internship, Project, Skill,
)
from app.utils import (
    PHOTO_MIN_IMAGE_SIZE, date_range, delete_upload, file_url, month_year,
    newest_first, pdf_page_count, private_file_url, save_upload,
)

bp = Blueprint("profile", __name__)


# ---------------------------------------------------------------------------
# Module registry: one entry per list module.
#   model     - SQLAlchemy model class
#   form      - Flask-WTF form class
#   relation  - name of the User relationship (current_user.<relation>)
#   sort      - function that orders the user's entries for display
#   display   - function returning (title, subtitle, meta) for the list page
#   upload    - optional file upload settings
# ---------------------------------------------------------------------------

MODULES = {
    "education": {
        "title": "Education",
        "singular": "education entry",
        "model": Education,
        "form": EducationForm,
        "relation": "education",
        "sort": lambda items: newest_first(items, "end_year", "start_year"),
        "display": lambda e: (
            e.level,
            ", ".join(x for x in [e.institution, e.board_university] if x),
            " | ".join(x for x in [date_range(e.start_year, e.end_year), e.score] if x),
        ),
    },
    "skills": {
        "title": "Skills",
        "singular": "skill",
        "model": Skill,
        "form": SkillForm,
        "relation": "skills",
        "sort": lambda items: sorted(items, key=lambda s: ((s.category or ""), s.name.lower())),
        "display": lambda s: (s.name, s.category, s.proficiency),
    },
    "certifications": {
        "title": "Certifications",
        "singular": "certification",
        "model": Certification,
        "form": CertificationForm,
        "relation": "certifications",
        "sort": lambda items: newest_first(items, "date"),
        "display": lambda c: (c.title, c.issuer, month_year(c.date)),
        "upload": {
            "field": "certificate_file",
            "column": "file_path",
            "folder": "certificates",
            "allowed": "ALLOWED_CERT_EXTENSIONS",
        },
    },
    "projects": {
        "title": "Projects",
        "singular": "project",
        "model": Project,
        "form": ProjectForm,
        "relation": "projects",
        "sort": lambda items: newest_first(items, "end_date", "start_date"),
        "display": lambda p: (p.title, p.tech_stack, date_range(p.start_date, p.end_date)),
    },
    "internships": {
        "title": "Internships",
        "singular": "internship",
        "model": Internship,
        "form": InternshipForm,
        "relation": "internships",
        "sort": lambda items: newest_first(items, "end_date", "start_date"),
        "display": lambda i: (i.role, i.company, date_range(i.start_date, i.end_date)),
    },
    "achievements": {
        "title": "Achievements",
        "singular": "achievement",
        "model": Achievement,
        "form": AchievementForm,
        "relation": "achievements",
        "sort": lambda items: newest_first(items, "date"),
        "display": lambda a: (a.title, a.description, month_year(a.date)),
    },
    "extracurriculars": {
        "title": "Extracurriculars",
        "singular": "activity",
        "model": Extracurricular,
        "form": ExtracurricularForm,
        "relation": "extracurriculars",
        "sort": lambda items: list(items),
        "display": lambda x: (x.activity, x.role, x.description),
    },
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def get_module_or_404(module_name):
    module = MODULES.get(module_name)
    if module is None:
        abort(404)
    return module


def get_owned_item_or_403(model, item_id):
    """Load a record and make sure it belongs to the logged-in user."""
    item = db.session.get(model, item_id)
    if item is None:
        abort(404)
    if item.user_id != current_user.id:
        abort(403)  # someone else's record: forbidden
    return item


def copy_form_to_item(form, item):
    """Copy every form field whose name matches a table column onto the record."""
    columns = item.__table__.columns.keys()
    for field in form:
        if field.name in columns and field.name not in ("id", "user_id"):
            setattr(item, field.name, field.data)
    # Bullets are edited as one-per-line text but stored as a JSON list.
    if "bullets_text" in form:
        item.set_bullets((form.bullets_text.data or "").splitlines())


def handle_module_upload(module, form, item):
    """
    Save a new uploaded file for this record. Returns False if it was rejected.
    A newly uploaded certificate starts unconfirmed (file_confirmed=False) so
    the owner must preview and confirm it before it is linked anywhere.
    """
    upload = module.get("upload")
    if not upload:
        return True
    file_data = form[upload["field"]].data
    if not file_data or not getattr(file_data, "filename", ""):
        return True  # no new file chosen: keep the existing one

    allowed = current_app.config[upload["allowed"]]
    # Photos get a smaller minimum size than certificates.
    min_size = PHOTO_MIN_IMAGE_SIZE if upload["folder"] == "photos" else None
    new_path, error, public_id = save_upload(
        file_data, upload["folder"], allowed, min_image_size=min_size)
    if new_path is None:
        form[upload["field"]].errors.append(
            error or "This file type is not allowed or the file is damaged.")
        return False
    # Remove the old file (cloud public_id stored on the record when present).
    delete_upload(getattr(item, upload["column"]),
                  getattr(item, "file_public_id", None))
    setattr(item, upload["column"], new_path)
    if hasattr(item, "file_public_id"):
        item.file_public_id = public_id
    if hasattr(item, "file_confirmed"):
        item.file_confirmed = False
    return True


def _new_file_submitted(module, form):
    """True when the form actually carried a new file for this module."""
    upload = module.get("upload")
    if not upload:
        return False
    file_data = form[upload["field"]].data
    return bool(file_data and getattr(file_data, "filename", ""))


def _needs_file_confirmation(module_name, item, new_file=False):
    """
    True when a certificate has an uploaded file the owner has not confirmed.
    Only a freshly uploaded file (new_file=True) triggers the confirm page;
    editing other fields of an unconfirmed cert does not.
    """
    return (module_name == "certifications" and new_file
            and item.file_path and not item.file_confirmed)


# ---------------------------------------------------------------------------
# Personal profile (one row per user, so no list page)
# ---------------------------------------------------------------------------

@bp.route("/", methods=["GET", "POST"])
@login_required
def edit_profile():
    profile = current_user.profile
    form = PersonalProfileForm(obj=profile)
    if request.method == "GET":
        form.name.data = current_user.name

    if form.validate_on_submit():
        current_user.name = form.name.data
        for field in ("headline", "phone", "location", "linkedin", "github",
                      "website", "bio", "summary"):
            setattr(profile, field, form[field].data)

        photo = form.photo.data
        if photo and getattr(photo, "filename", ""):
            new_path, error, public_id = save_upload(
                photo, "photos", current_app.config["ALLOWED_PHOTO_EXTENSIONS"],
                min_image_size=PHOTO_MIN_IMAGE_SIZE)
            if new_path is None:
                form.photo.errors.append(error or "Only valid JPG or PNG images are allowed.")
                return render_template("modules/profile_form.html", form=form, profile=profile,
                                       modules=MODULES, active="personal")
            delete_upload(profile.photo_path, profile.photo_public_id)
            profile.photo_path = new_path
            profile.photo_public_id = public_id
        elif form.remove_photo.data:
            delete_upload(profile.photo_path, profile.photo_public_id)
            profile.photo_path = None
            profile.photo_public_id = None

        db.session.commit()
        flash("Profile saved.", "success")
        return redirect(url_for("profile.edit_profile"))

    return render_template("modules/profile_form.html", form=form, profile=profile,
                           modules=MODULES, active="personal")


# ---------------------------------------------------------------------------
# Generic list / add / edit / delete for every module in MODULES
# ---------------------------------------------------------------------------

@bp.route("/<module_name>/")
@login_required
def list_items(module_name):
    module = get_module_or_404(module_name)
    items = module["sort"](getattr(current_user, module["relation"]).all())
    rows = [(item, module["display"](item)) for item in items]
    return render_template("modules/list.html", module=module, module_name=module_name,
                           rows=rows, modules=MODULES, active=module_name)


@bp.route("/<module_name>/add", methods=["GET", "POST"])
@login_required
def add_item(module_name):
    module = get_module_or_404(module_name)
    form = module["form"]()

    if form.validate_on_submit():
        new_file = _new_file_submitted(module, form)
        item = module["model"](user_id=current_user.id)
        copy_form_to_item(form, item)
        if handle_module_upload(module, form, item):
            db.session.add(item)
            db.session.commit()
            flash(f"{module['singular'].capitalize()} added.", "success")
            if _needs_file_confirmation(module_name, item, new_file):
                return redirect(url_for("profile.cert_confirm", item_id=item.id))
            return redirect(url_for("profile.list_items", module_name=module_name))

    return render_template("modules/form.html", form=form, module=module, module_name=module_name,
                           item=None, modules=MODULES, active=module_name)


@bp.route("/<module_name>/<int:item_id>/edit", methods=["GET", "POST"])
@login_required
def edit_item(module_name, item_id):
    module = get_module_or_404(module_name)
    item = get_owned_item_or_403(module["model"], item_id)
    form = module["form"](obj=item)
    if request.method == "GET" and "bullets_text" in form:
        form.bullets_text.data = "\n".join(item.get_bullets())

    if form.validate_on_submit():
        new_file = _new_file_submitted(module, form)
        copy_form_to_item(form, item)
        if handle_module_upload(module, form, item):
            db.session.commit()
            flash(f"{module['singular'].capitalize()} updated.", "success")
            if _needs_file_confirmation(module_name, item, new_file):
                return redirect(url_for("profile.cert_confirm", item_id=item.id))
            return redirect(url_for("profile.list_items", module_name=module_name))
        db.session.rollback()

    return render_template("modules/form.html", form=form, module=module, module_name=module_name,
                           item=item, modules=MODULES, active=module_name)


@bp.route("/<module_name>/<int:item_id>/delete", methods=["POST"])
@login_required
def delete_item(module_name, item_id):
    module = get_module_or_404(module_name)
    item = get_owned_item_or_403(module["model"], item_id)
    if module.get("upload"):
        delete_upload(getattr(item, module["upload"]["column"]),
                      getattr(item, "file_public_id", None))
    db.session.delete(item)
    db.session.commit()
    flash(f"{module['singular'].capitalize()} deleted.", "info")
    return redirect(url_for("profile.list_items", module_name=module_name))


# ---------------------------------------------------------------------------
# Certificate file confirmation (Layer 2)
#
# After a certificate file is uploaded the owner sees a preview and must
# confirm it is really their certificate. Until then the file is never
# linked on the resume or the public portfolio.
# ---------------------------------------------------------------------------

def _get_owned_certification(item_id):
    """Load a certification and make sure it belongs to the logged-in user."""
    return get_owned_item_or_403(Certification, item_id)


@bp.route("/certifications/<int:item_id>/confirm")
@login_required
def cert_confirm(item_id):
    """Preview page: show the uploaded file and ask the owner to confirm it."""
    item = _get_owned_certification(item_id)
    if not item.file_path:
        return redirect(url_for("profile.edit_item",
                                module_name="certifications", item_id=item.id))
    ext = item.file_path.rsplit(".", 1)[-1].lower()
    # pdf_page_count only works for local files; cloud URLs return None.
    pages = (pdf_page_count(item.file_path)
             if ext == "pdf" and not item.file_path.startswith("http") else None)
    return render_template(
        "modules/cert_confirm.html",
        item=item,
        module_name="certifications",
        modules=MODULES,
        active="certifications",
        file_url=url_for("profile.cert_download", item_id=item.id),
        file_ext=ext,
        page_count=pages,
    )


@bp.route("/certifications/<int:item_id>/confirm-file", methods=["POST"])
@login_required
def cert_confirm_file(item_id):
    """Owner confirmed the preview: mark the file as confirmed."""
    item = _get_owned_certification(item_id)
    item.file_confirmed = True
    db.session.commit()
    flash("Certificate file confirmed.", "success")
    return redirect(url_for("profile.list_items", module_name="certifications"))


@bp.route("/certifications/<int:item_id>/reupload", methods=["POST"])
@login_required
def cert_reupload(item_id):
    """Owner rejected the preview: delete the file and go back to the form."""
    item = _get_owned_certification(item_id)
    delete_upload(item.file_path, item.file_public_id)
    item.file_path = None
    item.file_public_id = None
    item.file_confirmed = False
    db.session.commit()
    flash("File removed. Upload the correct certificate instead.", "info")
    return redirect(url_for("profile.edit_item",
                            module_name="certifications", item_id=item.id))


@bp.route("/certifications/<int:item_id>/file")
@login_required
def cert_download(item_id):
    """
    Owner-only certificate file access. Local files redirect to /static;
    Cloudinary files get a fresh signed download URL (the account's public
    delivery URLs are ACL-blocked, and cert files should stay private anyway).
    """
    item = _get_owned_certification(item_id)
    if not item.file_path:
        abort(404)
    if item.file_path.startswith(("http://", "https://")) and item.file_public_id:
        ext = item.file_path.rsplit(".", 1)[-1].lower()
        return redirect(private_file_url(item.file_public_id, ext))
    return redirect(file_url(item.file_path))
