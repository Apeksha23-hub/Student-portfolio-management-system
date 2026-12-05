"""Small helper functions shared by several blueprints."""
import io
import os
import re
import secrets
from datetime import date, datetime

import requests
from flask import current_app
from werkzeug.utils import secure_filename


# ---------------------------------------------------------------------------
# Public portfolio slug
# ---------------------------------------------------------------------------

def slugify(text, max_length=30):
    """'Asha  Rao!' -> 'asha-rao' (lowercase letters, digits and hyphens only)."""
    text = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return text[:max_length].strip("-") or "student"


def generate_unique_slug(name):
    """
    Public portfolio slug like 'asha-rao-3f9a1c'.
    The 6 hex characters come from the secrets module, so links cannot be
    guessed and never reveal the user's database ID.
    """
    from app.models import Profile  # local import avoids a circular import

    while True:
        slug = f"{slugify(name)}-{secrets.token_hex(3)}"
        if not Profile.query.filter_by(public_slug=slug).first():
            return slug


# ---------------------------------------------------------------------------
# File uploads
# ---------------------------------------------------------------------------

# First bytes ("magic numbers") of each allowed file type. Checking them
# stops someone from uploading e.g. an .exe renamed to .png.
_FILE_SIGNATURES = {
    "pdf": [b"%PDF"],
    "png": [b"\x89PNG\r\n\x1a\n"],
    "jpg": [b"\xff\xd8\xff"],
    "jpeg": [b"\xff\xd8\xff"],
}

# Certificates must be at least this many pixels; profile photos a bit less.
CERT_MIN_IMAGE_SIZE = (200, 200)
PHOTO_MIN_IMAGE_SIZE = (100, 100)


def _check_pdf(data):
    """Return an error message if the bytes are not a readable, unencrypted PDF."""
    try:
        from pypdf import PdfReader  # local import: only needed for PDFs
    except ImportError:
        return "PDF checking is not available on this server."
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            return "This PDF is password-protected and cannot be used as a certificate."
        if len(reader.pages) == 0:
            return "This PDF has no pages."
    except Exception:
        return "This file is not a valid PDF or image."
    return None


def _check_image(data, min_size):
    """
    Return an error message if the bytes are not a valid image, or if the
    image is smaller than min_size (width, height) in pixels.
    """
    try:
        from PIL import Image  # Pillow
    except ImportError:
        return "Image checking is not available on this server."
    try:
        # verify() checks the file structure; then reopen to read the size.
        probe = Image.open(io.BytesIO(data))
        probe.verify()
        image = Image.open(io.BytesIO(data))
        width, height = image.size
    except Exception:
        return "This file is not a valid PDF or image."
    if width < min_size[0] or height < min_size[1]:
        return f"Image is too small to be a certificate (minimum {min_size[0]} x {min_size[1]} px)."
    return None


def check_file_contents(extension, data, min_image_size=None):
    """
    Layer-2 content check: actually open the file with Pillow (images) or
    pypdf (PDFs). Returns an error message string, or None when the file is OK.
    """
    if extension == "pdf":
        return _check_pdf(data)
    if extension in ("jpg", "jpeg", "png"):
        return _check_image(data, min_image_size or CERT_MIN_IMAGE_SIZE)
    return None


def pdf_page_count(relative_path):
    """Number of pages in an uploaded PDF, or None if it cannot be read."""
    if not relative_path or not relative_path.lower().endswith(".pdf"):
        return None
    full_path = os.path.join(current_app.static_folder, *relative_path.split("/"))
    try:
        from pypdf import PdfReader
        with open(full_path, "rb") as handle:
            return len(PdfReader(handle).pages)
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Cloudinary cloud storage (optional, SIGNED uploads)
#
# Uploads are signed with the API secret, so only this server can push files
# (an unsigned preset would let anyone upload to the account). When
# credentials are configured the DB stores the secure URL and the file's
# public_id (needed for later deletion). Without credentials, files stay in
# static/uploads (local development and tests).
# ---------------------------------------------------------------------------

def _cloudinary_credentials():
    """
    Return (cloud_name, api_key, api_secret) or (None, None, None).
    Accepts either CLOUDINARY_URL=cloudinary://key:secret@cloud or the three
    separate variables.
    """
    # Strip whitespace/quotes — env vars pasted into dashboards often carry
    # a trailing space or surrounding quotes, which breaks the signature.
    url = (current_app.config.get("CLOUDINARY_URL") or "").strip().strip("'\"")
    match = re.match(r"cloudinary://(\d+):([^@]+)@(\w+)", url)
    if match:
        return (match.group(3), match.group(1), match.group(2).strip())
    return tuple((current_app.config.get(k) or "").strip().strip("'\"")
                 for k in ("CLOUDINARY_CLOUD_NAME", "CLOUDINARY_API_KEY",
                           "CLOUDINARY_API_SECRET"))


def _cloudinary_enabled():
    cloud, key, secret = _cloudinary_credentials()
    return bool(cloud and key and secret)


def _cloudinary_sign(params, api_secret):
    """Cloudinary signature: SHA1 of sorted 'k=v' pairs joined by '&' + secret."""
    import hashlib
    to_sign = "&".join(f"{k}={params[k]}" for k in sorted(params)) + api_secret
    return hashlib.sha1(to_sign.encode()).hexdigest()


def _save_to_cloudinary(data, filename, subfolder):
    """
    Signed upload to Cloudinary. The public_id is deterministic
    (meritly/<subfolder>/<random-name>) so we can also rebuild it later, but
    the DB stores it explicitly anyway. Returns (secure_url, public_id).
    Raises on failure — we never silently fall back to local disk.
    """
    cloud, api_key, api_secret = _cloudinary_credentials()
    import time
    # public_id already contains the folder path — do NOT also send "folder",
    # Cloudinary would prepend it again (meritly/x/meritly/x/... duplication).
    public_id = f"meritly/{subfolder}/{filename.rsplit('.', 1)[0]}"
    params = {
        "public_id": public_id,
        "timestamp": str(int(time.time())),
    }
    params["signature"] = _cloudinary_sign(params, api_secret)
    resp = requests.post(
        f"https://api.cloudinary.com/v1_1/{cloud}/auto/upload",
        data={**params, "api_key": api_key},
        files={"file": (filename, data)},
        timeout=30,
    )
    resp.raise_for_status()
    url = resp.json().get("secure_url")
    if not url:
        raise ValueError("Cloudinary returned no URL")
    return url, public_id


def _cloudinary_delete(public_id=None, url=None):
    """
    Best-effort delete from Cloudinary (signed destroy call). Prefers the
    stored public_id; falls back to parsing it out of the URL for files
    uploaded before public_ids were stored. Any error is ignored — an
    orphaned cloud file must never break the user flow.
    """
    cloud, api_key, api_secret = _cloudinary_credentials()
    if not (cloud and api_key and api_secret):
        return
    if not public_id and url:
        match = re.search(r"/upload/(?:v\d+/)?(.+?)\.[a-zA-Z0-9]+$", url)
        public_id = match.group(1) if match else None
    if not public_id:
        return
    import time
    timestamp = str(int(time.time()))
    for resource_type in ("image", "raw"):
        # resource_type lives in the URL path, not the signed params.
        params = {"public_id": public_id, "timestamp": timestamp}
        params["signature"] = _cloudinary_sign(params, api_secret)
        try:
            requests.post(
                f"https://api.cloudinary.com/v1_1/{cloud}/{resource_type}/destroy",
                data={**params, "api_key": api_key},
                timeout=15,
            )
        except Exception:
            pass


def file_url(path):
    """
    Turn a stored file path into a usable URL. Cloud URLs (Cloudinary) are
    returned unchanged; local 'uploads/...' paths go through url_for('static').
    Available in every template as {{ file_url(...) }}.
    """
    from flask import url_for
    if not path:
        return ""
    if path.startswith(("http://", "https://")):
        return path
    return url_for("static", filename=path)


def private_file_url(public_id, extension=""):
    """
    Short-lived AUTHENTICATED Cloudinary download URL (api.cloudinary.com
    endpoint signed with the API secret). Needed because this account's
    delivery URLs are ACL-blocked for PDFs — and certificate files should
    never be publicly accessible anyway. Only call this inside a request
    for an owner-authenticated page.
    """
    import cloudinary
    import cloudinary.utils
    cloud, key, secret = _cloudinary_credentials()
    cloudinary.config(cloud_name=cloud, api_key=key, api_secret=secret)
    # type="upload" is required — without it the endpoint looks in the wrong
    # media namespace and returns 404. No attachment flag: the browser should
    # display PDFs inline (preview page); users can still save from there.
    return cloudinary.utils.private_download_url(
        public_id, format=extension or None, type="upload")


def save_upload(file_storage, subfolder, allowed_extensions, min_image_size=None):
    """
    Validate and store an uploaded file. Checks the extension, the file's
    first bytes (signatures) and then opens the file with Pillow/pypdf so
    fake or damaged files are rejected.

    Storage: Cloudinary when configured (returns a secure URL), otherwise
    static/uploads/<subfolder>/ with a random name.
    Returns (path, error, public_id): path is a URL or a static-relative
    path, or None on failure; error is a message to show in the form;
    public_id is the Cloudinary public_id (None for local files) — store it
    so the file can be deleted from the cloud later.
    """
    original = secure_filename(file_storage.filename or "")
    extension = original.rsplit(".", 1)[-1].lower() if "." in original else ""
    if extension not in allowed_extensions:
        return None, "This file type is not allowed.", None

    header = file_storage.stream.read(8)
    file_storage.stream.seek(0)
    if not any(header.startswith(sig) for sig in _FILE_SIGNATURES.get(extension, [])):
        return None, "This file is not a valid PDF or image.", None

    # Read the whole file (max 2 MB) so Pillow/pypdf can inspect the content.
    data = file_storage.stream.read()
    file_storage.stream.seek(0)
    content_error = check_file_contents(extension, data, min_image_size)
    if content_error:
        return None, content_error, None

    # Random stored name: never trust or reuse the user's file name.
    stored_name = f"{secrets.token_hex(16)}.{extension}"

    if _cloudinary_enabled():
        try:
            url, public_id = _save_to_cloudinary(data, stored_name, subfolder)
        except Exception as exc:
            # Log status + Cloudinary's error body (contains no secrets) so
            # production failures can be diagnosed from Render logs.
            resp = getattr(exc, "response", None)
            if resp is not None:
                current_app.logger.warning(
                    "Cloudinary upload failed: %s %s",
                    resp.status_code, resp.text[:300])
            else:
                current_app.logger.warning(
                    "Cloudinary upload failed: %s", type(exc).__name__)
            return None, "Upload to cloud storage failed. Please try again.", None
        return url, None, public_id

    folder = os.path.join(current_app.config["UPLOAD_FOLDER"], subfolder)
    os.makedirs(folder, exist_ok=True)
    file_storage.save(os.path.join(folder, stored_name))
    return f"uploads/{subfolder}/{stored_name}", None, None


def delete_upload(path_or_url, public_id=None):
    """
    Remove a previously uploaded file: cloud files go through the signed
    Cloudinary destroy API (public_id preferred, URL parsed as fallback),
    local files are deleted from disk. Missing files are ignored.
    """
    if not path_or_url:
        return
    if path_or_url.startswith(("http://", "https://")):
        _cloudinary_delete(public_id=public_id, url=path_or_url)
        return
    if not path_or_url.startswith("uploads/"):
        return
    # "uploads/photos/abc.png" -> <UPLOAD_FOLDER>/photos/abc.png
    full_path = os.path.join(current_app.config["UPLOAD_FOLDER"], *path_or_url.split("/")[1:])
    if os.path.isfile(full_path):
        os.remove(full_path)


# ---------------------------------------------------------------------------
# Colours and template keys
# ---------------------------------------------------------------------------

_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def valid_hex_color(value, default=""):
    """
    Return value only when it is a 6-digit hex colour like #2F5D4C.
    Anything else (empty, named colour, bad user input) falls back to default.
    """
    value = (value or "").strip()
    return value if _HEX_COLOR_RE.match(value) else default


# ---------------------------------------------------------------------------
# Sorting and formatting
# ---------------------------------------------------------------------------

def _sortable(value):
    if value is None:
        return float("-inf")
    if isinstance(value, (date, datetime)):
        return value.toordinal()
    return float(value)


def newest_first(items, end_attr, start_attr=None):
    """
    Sort entries newest first. Ongoing entries (start set, no end) come first,
    then by end (or start) date/year. Done in Python so it works on any database.
    """
    def sort_key(item):
        end = getattr(item, end_attr, None)
        start = getattr(item, start_attr, None) if start_attr else None
        ongoing = end is None and start is not None
        return (ongoing, _sortable(end if end is not None else start), _sortable(start))

    return sorted(items, key=sort_key, reverse=True)


def month_year(value):
    """date(2025, 1, 5) -> 'Jan 2025'. Used as a Jinja filter."""
    return value.strftime("%b %Y") if value else ""


def pretty_url(url):
    """'https://www.github.com/asha/' -> 'github.com/asha' for display."""
    text = re.sub(r"^https?://(www\.)?", "", url or "", flags=re.IGNORECASE)
    return text.rstrip("/")


def date_range(start, end):
    """'Jan 2024 - Present', 'Jan 2024 - Jun 2024', or '' when no dates."""
    if isinstance(start, int) or isinstance(end, int):
        left, right = (str(start) if start else ""), (str(end) if end else "")
    else:
        left, right = month_year(start), month_year(end)
    if left and right:
        return left if left == right else f"{left} - {right}"
    if left:
        return f"{left} - Present"
    return right


# ---------------------------------------------------------------------------
# Profile completeness
# ---------------------------------------------------------------------------

def profile_completeness(user):
    """
    Returns (percent, missing) where missing is a list of
    (tip text, module name) for the dashboard. module None = personal profile.
    """
    p = user.profile
    checks = [
        ("Add a headline", bool(p.headline), None),
        ("Write a short bio", bool(p.bio), None),
        ("Add a professional summary", bool(p.summary), None),
        ("Add phone and location", bool(p.phone and p.location), None),
        ("Add your LinkedIn or GitHub", bool(p.linkedin or p.github), None),
        ("Upload a profile photo", bool(p.photo_path), None),
        ("Add your education", user.education.count() > 0, "education"),
        ("Add at least 3 skills", user.skills.count() >= 3, "skills"),
        ("Add a project", user.projects.count() > 0, "projects"),
        ("Add an internship", user.internships.count() > 0, "internships"),
        ("Add a certification", user.certifications.count() > 0, "certifications"),
        ("Add an achievement", user.achievements.count() > 0, "achievements"),
        ("Add an extracurricular activity", user.extracurriculars.count() > 0, "extracurriculars"),
    ]
    done = sum(1 for _, ok, _ in checks if ok)
    percent = round(done * 100 / len(checks))
    missing = [(tip, module) for tip, ok, module in checks if not ok]
    return percent, missing
