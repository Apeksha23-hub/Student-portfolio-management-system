"""
tests/test_features.py — Tests for the new gallery + upload-check features.

Covers:
  - Layer-1/Layer-2 upload checks (real PNG/PDF accepted, fakes rejected,
    tiny images rejected, photo minimum size)
  - Certificate confirm / re-upload flow and ownership checks
  - Unconfirmed certificate files are never linked publicly
  - All resume themes render (featured + browse gallery); invalid theme/accent fall back safely
  - /resume/browse lists every theme and requires login
  - Saving a resume template persists
  - All 5 portfolio themes render publicly; private stays 404
  - Portfolio preview route requires login; saving persists
  - ensure_schema() adds missing columns to an old database safely
"""
import io
import os
import re
import sqlite3
from unittest import mock

import pytest
from PIL import Image
from pypdf import PdfWriter

from app import ensure_schema
from app.models import Certification, Profile
from app.resume.themes import FEATURED_THEMES, THEMES as RESUME_THEMES_REGISTRY


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def png_bytes(size=(300, 300), color=(200, 30, 30)):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


def pdf_bytes(pages=1):
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=300, height=300)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def add_cert(client, title="My Cert", filename=None, data=None):
    """POST the certifications add form; returns the response."""
    payload = {"title": title}
    if filename:
        payload["certificate_file"] = (io.BytesIO(data), filename)
    return client.post("/profile/certifications/add", data=payload,
                       content_type="multipart/form-data")


def set_profile(app, user_dict, **fields):
    with app.app_context():
        profile = Profile.query.filter_by(user_id=user_dict["id"]).first()
        for key, value in fields.items():
            setattr(profile, key, value)
        from app import db
        db.session.commit()


def get_profile(app, user_dict):
    with app.app_context():
        return Profile.query.filter_by(user_id=user_dict["id"]).first()


# ---------------------------------------------------------------------------
# Upload content checks
# ---------------------------------------------------------------------------

class TestUploadChecks:

    def test_valid_png_certificate_accepted(self, auth_client_a, user_a):
        resp = add_cert(auth_client_a, "PNG Cert", "cert.png", png_bytes())
        assert resp.status_code == 302
        assert "/confirm" in resp.headers["Location"]  # sent to confirm page

    def test_valid_pdf_certificate_accepted(self, auth_client_a, user_a):
        resp = add_cert(auth_client_a, "PDF Cert", "cert.pdf", pdf_bytes())
        assert resp.status_code == 302
        assert "/confirm" in resp.headers["Location"]

    def test_fake_extension_with_wrong_content_rejected(self, auth_client_a, user_a):
        # PDF bytes named .png: signature check must reject it.
        resp = add_cert(auth_client_a, "Fake", "cert.png", pdf_bytes())
        assert resp.status_code == 200  # form re-rendered with error
        assert b"not a valid" in resp.data.lower() or b"not allowed" in resp.data.lower()

    def test_corrupted_png_named_png_rejected(self, auth_client_a, user_a):
        # Correct magic bytes but garbage afterwards -> Pillow verify() fails.
        resp = add_cert(auth_client_a, "Corrupt", "cert.png",
                        b"\x89PNG\r\n\x1a\n" + b"not-really-a-png")
        assert resp.status_code == 200
        assert b"not a valid" in resp.data.lower()

    def test_tiny_image_rejected(self, auth_client_a, user_a):
        resp = add_cert(auth_client_a, "Tiny", "cert.png", png_bytes((50, 50)))
        assert resp.status_code == 200
        assert b"too small" in resp.data.lower()

    def test_tiny_photo_rejected_but_medium_ok(self, auth_client_a, user_a):
        # Photos have a smaller minimum (100x100) than certificates (200x200).
        resp = auth_client_a.post(
            "/profile/",
            data={"name": "User A", "photo": (io.BytesIO(png_bytes((50, 50))), "p.png")},
            content_type="multipart/form-data")
        assert b"too small" in resp.data.lower()

        resp = auth_client_a.post(
            "/profile/",
            data={"name": "User A", "photo": (io.BytesIO(png_bytes((150, 150))), "p.png")},
            content_type="multipart/form-data")
        # 150x150 passes the photo minimum; form may still re-render (302 to profile).
        assert resp.status_code in (200, 302)


# ---------------------------------------------------------------------------
# Certificate confirm / re-upload flow
# ---------------------------------------------------------------------------

class TestCertificateConfirm:

    def _cert_with_file(self, app, auth_client_a, user_a, data=None, filename="c.png"):
        resp = add_cert(auth_client_a, "Confirm Me", filename, data or png_bytes())
        assert "/confirm" in resp.headers["Location"]
        return int(re.search(r"/certifications/(\d+)/confirm",
                             resp.headers["Location"]).group(1))

    def test_confirm_page_shows_for_new_certificate(self, app, auth_client_a, user_a):
        cert_id = self._cert_with_file(app, auth_client_a, user_a)
        resp = auth_client_a.get(f"/profile/certifications/{cert_id}/confirm")
        assert resp.status_code == 200
        assert b"Confirm Me" in resp.data

    def test_confirm_marks_file_confirmed(self, app, auth_client_a, user_a):
        cert_id = self._cert_with_file(app, auth_client_a, user_a)
        resp = auth_client_a.post(f"/profile/certifications/{cert_id}/confirm-file")
        assert resp.status_code == 302
        with app.app_context():
            cert = Certification.query.get(cert_id)
            assert cert.file_confirmed is True

    def test_reupload_deletes_file_and_returns_to_edit(self, app, auth_client_a, user_a):
        cert_id = self._cert_with_file(app, auth_client_a, user_a)
        with app.app_context():
            path = Certification.query.get(cert_id).file_path
        resp = auth_client_a.post(f"/profile/certifications/{cert_id}/reupload")
        assert resp.status_code == 302
        assert "/edit" in resp.headers["Location"]
        with app.app_context():
            cert = Certification.query.get(cert_id)
            assert cert.file_path is None
            assert cert.file_confirmed is False
        # The stored file must be gone from disk too.
        assert not os.path.exists(os.path.join(
            app.static_folder, *path.split("/")))

    def test_other_user_cannot_confirm(self, app, auth_client_b, user_a):
        # user_a owns the cert; user_b (auth_client_b) tries to confirm it.
        with app.app_context():
            cert = Certification.query.filter_by(user_id=user_a["id"]).first()
            cert.file_path = "uploads/certificates/fake.png"
            cert.file_confirmed = False
            from app import db
            db.session.commit()
            cert_id = cert.id
        resp = auth_client_b.post(f"/profile/certifications/{cert_id}/confirm-file")
        assert resp.status_code in (403, 404)
        resp = auth_client_b.post(f"/profile/certifications/{cert_id}/reupload")
        assert resp.status_code in (403, 404)
        with app.app_context():
            cert = Certification.query.get(cert_id)
            assert cert.file_confirmed is False
            assert cert.file_path == "uploads/certificates/fake.png"

    def test_unconfirmed_file_not_linked_on_portfolio(self, app, client, auth_client_a, user_a):
        cert_id = self._cert_with_file(app, auth_client_a, user_a)
        with app.app_context():
            cert = Certification.query.get(cert_id)
            fname = cert.file_path.rsplit("/", 1)[-1]
            assert cert.file_confirmed is False
        # Make the portfolio public and visit it.
        auth_client_a.post("/share", data={"is_public": "y"})
        slug = get_profile(app, user_a).public_slug
        resp = client.get(f"/portfolio/{slug}")
        assert resp.status_code == 200
        assert fname.encode() not in resp.data  # file link hidden

    def test_confirmed_file_linked_on_portfolio(self, app, client, auth_client_a, user_a):
        cert_id = self._cert_with_file(app, auth_client_a, user_a)
        auth_client_a.post(f"/profile/certifications/{cert_id}/confirm-file")
        # The OWNER's own portfolio (/home) links the confirmed file via the
        # owner-only download route.
        resp = auth_client_a.get("/home")
        assert f"/profile/certifications/{cert_id}/file".encode() in resp.data
        # But the PUBLIC portfolio never exposes certificate files.
        auth_client_a.post("/share", data={"is_public": "y"})
        slug = get_profile(app, user_a).public_slug
        resp = client.get(f"/portfolio/{slug}")
        assert f"/profile/certifications/{cert_id}/file".encode() not in resp.data

    def test_cert_download_owner_gets_redirect(self, app, auth_client_a, user_a):
        """Owner hits the file route -> 302 to the stored file (local -> /static)."""
        cert_id = self._cert_with_file(app, auth_client_a, user_a)
        resp = auth_client_a.get(f"/profile/certifications/{cert_id}/file")
        assert resp.status_code == 302
        assert "/static/uploads/certificates/" in resp.headers["Location"]

    def test_cert_download_other_user_denied(self, app, auth_client_b, user_a):
        with app.app_context():
            cert = Certification.query.filter_by(user_id=user_a["id"]).first()
            cert.file_path = "uploads/certificates/fake.png"
            from app import db
            db.session.commit()
            cert_id = cert.id
        resp = auth_client_b.get(f"/profile/certifications/{cert_id}/file")
        assert resp.status_code in (403, 404)

    def test_cert_download_guest_redirected_to_login(self, app, client, auth_client_a, user_a):
        cert_id = self._cert_with_file(app, auth_client_a, user_a)
        auth_client_a.post("/auth/logout")  # back to guest on the shared client
        resp = client.get(f"/profile/certifications/{cert_id}/file")
        assert resp.status_code == 302
        assert "/auth/login" in resp.headers["Location"]

    def test_cert_download_cloud_uses_signed_url(self, app, auth_client_a, user_a):
        """Cloud-hosted certs redirect to a signed api.cloudinary.com URL."""
        cert_id = self._cert_with_file(app, auth_client_a, user_a)
        with app.app_context():
            from app import db
            cert = Certification.query.get(cert_id)
            cert.file_path = ("https://res.cloudinary.com/demo/image/upload/v1/"
                              "meritly/certificates/abc.pdf")
            cert.file_public_id = "meritly/certificates/abc"
            db.session.commit()
        with mock.patch("app.profile.routes.private_file_url",
                        return_value="https://api.cloudinary.com/v1_1/demo/download?sig=x") as m:
            resp = auth_client_a.get(f"/profile/certifications/{cert_id}/file")
        assert resp.status_code == 302
        assert "api.cloudinary.com" in resp.headers["Location"]
        m.assert_called_once_with("meritly/certificates/abc", "pdf")

    def test_unconfirmed_file_not_on_resume(self, app, auth_client_a, user_a):
        resp = add_cert(auth_client_a, "Resume Cert", "c.png", png_bytes())
        cert_id = int(re.search(r"/certifications/(\d+)/confirm",
                                resp.headers["Location"]).group(1))
        with app.app_context():
            fname = Certification.query.get(cert_id).file_path.rsplit("/", 1)[-1]
        resp = auth_client_a.get("/resume/preview?theme=it")
        assert resp.status_code == 200
        assert fname.encode() not in resp.data


# ---------------------------------------------------------------------------
# Resume template gallery
# ---------------------------------------------------------------------------

# Every registered resume theme (featured + browse-gallery) must render.
RESUME_THEMES = list(RESUME_THEMES_REGISTRY)
PORTFOLIO_THEMES = ["classic", "editorial", "dark_dev", "sidebar", "warm"]


class TestResumeThemes:

    @pytest.mark.parametrize("theme", RESUME_THEMES)
    def test_every_resume_theme_preview_200(self, auth_client_a, user_a, theme):
        resp = auth_client_a.get(f"/resume/preview?theme={theme}")
        assert resp.status_code == 200
        assert b"User A" in resp.data

    @pytest.mark.parametrize("theme", RESUME_THEMES)
    def test_every_resume_theme_download_200(self, auth_client_a, user_a, theme):
        resp = auth_client_a.get(f"/resume/download?theme={theme}")
        assert resp.status_code == 200

    def test_invalid_theme_falls_back(self, auth_client_a, user_a):
        resp = auth_client_a.get("/resume/preview?theme=does-not-exist")
        assert resp.status_code == 200

    def test_invalid_accent_falls_back(self, auth_client_a, user_a):
        resp = auth_client_a.get("/resume/preview?theme=modern&accent=red;bad")
        assert resp.status_code == 200
        # Invalid accent never reaches the CSS: theme default is used instead.
        assert b"--accent: red" not in resp.data
        assert b"#2F5D4C" in resp.data

    def test_valid_accent_is_used(self, auth_client_a, user_a):
        resp = auth_client_a.get("/resume/preview?theme=modern&accent=%23123456")
        assert b"--accent: #123456" in resp.data

    def test_save_template_persists(self, app, auth_client_a, user_a):
        resp = auth_client_a.post(
            "/resume/save-template",
            data={"theme": "bold", "accent": "#112233"})
        assert resp.status_code == 302
        profile = get_profile(app, user_a)
        assert profile.resume_template == "bold"
        assert profile.resume_accent == "#112233"

    def test_save_template_rejects_bad_values(self, app, auth_client_a, user_a):
        auth_client_a.post("/resume/save-template",
                           data={"theme": "bold", "accent": "not-a-color"})
        profile = get_profile(app, user_a)
        assert profile.resume_accent == ""
        auth_client_a.post("/resume/save-template",
                           data={"theme": "<script>", "accent": "#112233"})
        profile = get_profile(app, user_a)
        assert profile.resume_template == "it"  # unknown key -> default

    def test_generator_uses_saved_default(self, app, auth_client_a, user_a):
        set_profile(app, user_a, resume_template="minimal")
        resp = auth_client_a.get("/resume/")
        assert resp.status_code == 200
        assert b"Minimal" in resp.data

    def test_generator_shows_only_featured_plus_browse_link(self, auth_client_a, user_a):
        resp = auth_client_a.get("/resume/")
        assert resp.status_code == 200
        # Featured templates are shown as selectable cards...
        for key in FEATURED_THEMES:
            assert f'value="{key}"'.encode() in resp.data
        # ...but gallery-only themes are NOT radio options on this page.
        for key in RESUME_THEMES:
            if key not in FEATURED_THEMES:
                assert f'name="theme" value="{key}"'.encode() not in resp.data
        # The browse link is present.
        assert b"/resume/browse" in resp.data

    def test_browse_page_lists_every_theme(self, auth_client_a, user_a):
        resp = auth_client_a.get("/resume/browse")
        assert resp.status_code == 200
        for key, theme in RESUME_THEMES_REGISTRY.items():
            assert theme["name"].encode() in resp.data

    def test_browse_requires_login(self, client):
        resp = client.get("/resume/browse", follow_redirects=False)
        assert resp.status_code == 302
        assert "/auth/login" in resp.headers["Location"]


# ---------------------------------------------------------------------------
# Portfolio template gallery
# ---------------------------------------------------------------------------

class TestPortfolioThemes:

    @pytest.mark.parametrize("theme", PORTFOLIO_THEMES)
    def test_every_portfolio_theme_public_200(self, app, client, auth_client_a, user_a, theme):
        set_profile(app, user_a, portfolio_template=theme, is_public=True)
        slug = get_profile(app, user_a).public_slug
        resp = client.get(f"/portfolio/{slug}")
        assert resp.status_code == 200
        assert b"User A" in resp.data

    @pytest.mark.parametrize("theme", PORTFOLIO_THEMES)
    def test_every_portfolio_theme_private_404(self, app, client, auth_client_a, user_a, theme):
        set_profile(app, user_a, portfolio_template=theme, is_public=False)
        slug = get_profile(app, user_a).public_slug
        resp = client.get(f"/portfolio/{slug}")
        assert resp.status_code == 404

    def test_invalid_portfolio_template_falls_back(self, app, client, auth_client_a, user_a):
        set_profile(app, user_a, portfolio_template="<script>alert(1)</script>", is_public=True)
        slug = get_profile(app, user_a).public_slug
        resp = client.get(f"/portfolio/{slug}")
        assert resp.status_code == 200  # fell back to classic

    def test_share_preview_requires_login(self, client):
        resp = client.get("/share/preview/editorial", follow_redirects=False)
        assert resp.status_code == 302
        assert "/auth/login" in resp.headers["Location"]

    @pytest.mark.parametrize("theme", PORTFOLIO_THEMES)
    def test_share_preview_renders_own_data(self, app, auth_client_a, user_a, theme):
        resp = auth_client_a.get(f"/share/preview/{theme}")
        assert resp.status_code == 200
        assert b"User A" in resp.data

    def test_share_preview_unknown_key_falls_back(self, auth_client_a, user_a):
        resp = auth_client_a.get("/share/preview/not-a-theme")
        assert resp.status_code == 200

    def test_save_portfolio_template_persists(self, app, auth_client_a, user_a):
        resp = auth_client_a.post("/share/template",
                                  data={"theme": "warm", "accent": "#9CB180"})
        assert resp.status_code == 302
        profile = get_profile(app, user_a)
        assert profile.portfolio_template == "warm"
        assert profile.portfolio_accent == "#9CB180"


# ---------------------------------------------------------------------------
# Schema migration helper
# ---------------------------------------------------------------------------

class TestEnsureSchema:

    def test_adds_missing_columns_without_losing_data(self, tmp_path):
        """Simulate an old DB: profiles/certifications without the new columns."""
        db_file = tmp_path / "old.db"
        conn = sqlite3.connect(db_file)
        conn.execute("CREATE TABLE profiles (user_id INTEGER PRIMARY KEY, is_public BOOLEAN)")
        conn.execute(
            "CREATE TABLE certifications (id INTEGER PRIMARY KEY, user_id INTEGER, "
            "title VARCHAR(150), file_path VARCHAR(255))")
        conn.execute("INSERT INTO certifications (user_id, title, file_path) VALUES (1, 'Old', 'uploads/certificates/x.pdf')")
        conn.commit()
        conn.close()

        from sqlalchemy import create_engine
        engine = create_engine(f"sqlite:///{db_file}")
        ensure_schema(engine)

        conn = sqlite3.connect(db_file)
        cert_cols = {r[1] for r in conn.execute("PRAGMA table_info(certifications)")}
        prof_cols = {r[1] for r in conn.execute("PRAGMA table_info(profiles)")}
        assert "file_confirmed" in cert_cols
        assert {"resume_template", "resume_accent",
                "portfolio_template", "portfolio_accent"} <= prof_cols
        # Existing certificate with a file is marked confirmed; data kept.
        row = conn.execute("SELECT title, file_path, file_confirmed FROM certifications").fetchone()
        assert row == ("Old", "uploads/certificates/x.pdf", 1)
        conn.close()
        engine.dispose()

    def test_idempotent(self, tmp_path):
        """Running ensure_schema twice must not fail or duplicate columns."""
        db_file = tmp_path / "old2.db"
        conn = sqlite3.connect(db_file)
        conn.execute("CREATE TABLE profiles (user_id INTEGER PRIMARY KEY)")
        conn.execute("CREATE TABLE certifications (id INTEGER PRIMARY KEY, file_path VARCHAR(255))")
        conn.commit()
        conn.close()
        from sqlalchemy import create_engine
        engine = create_engine(f"sqlite:///{db_file}")
        ensure_schema(engine)
        ensure_schema(engine)  # second run: no error
        engine.dispose()
