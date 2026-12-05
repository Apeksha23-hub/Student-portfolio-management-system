"""
tests/test_cloudinary.py — cloud storage upload path.

Cloudinary's API is mocked (app.utils.requests.post); the validation,
signature generation, fallback logic and URL handling run for real.
"""
import io
from unittest import mock

import pytest
from werkzeug.datastructures import FileStorage

from app.utils import delete_upload, file_url, save_upload

CLOUD_URL = ("https://res.cloudinary.com/demo/image/upload/v123456/"
             "meritly/photos/abc123.png")


@pytest.fixture()
def cloud_on(app):
    """Enable SIGNED Cloudinary credentials (never an unsigned preset)."""
    keys = ("CLOUDINARY_URL", "CLOUDINARY_CLOUD_NAME",
            "CLOUDINARY_API_KEY", "CLOUDINARY_API_SECRET")
    old = {k: app.config.get(k) for k in keys}
    app.config["CLOUDINARY_URL"] = ""
    app.config["CLOUDINARY_CLOUD_NAME"] = "demo"
    app.config["CLOUDINARY_API_KEY"] = "123456789"
    app.config["CLOUDINARY_API_SECRET"] = "testsecret"
    yield
    for k, v in old.items():
        app.config[k] = v


@pytest.fixture()
def cloud_url_on(app):
    """Same credentials supplied via CLOUDINARY_URL instead of parts."""
    keys = ("CLOUDINARY_URL", "CLOUDINARY_CLOUD_NAME",
            "CLOUDINARY_API_KEY", "CLOUDINARY_API_SECRET")
    old = {k: app.config.get(k) for k in keys}
    app.config["CLOUDINARY_URL"] = "cloudinary://123456789:testsecret@demo"
    app.config["CLOUDINARY_CLOUD_NAME"] = ""
    app.config["CLOUDINARY_API_KEY"] = ""
    app.config["CLOUDINARY_API_SECRET"] = ""
    yield
    for k, v in old.items():
        app.config[k] = v


def _png_bytes(size=(400, 300)):
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", size, "green").save(buf, "PNG")
    return buf.getvalue()


def _upload_file(data, filename="cert.png"):
    return FileStorage(stream=io.BytesIO(data), filename=filename)


def _mock_cloudinary(url=CLOUD_URL):
    resp = mock.Mock()
    resp.json.return_value = {"secure_url": url}
    return mock.patch("app.utils.requests.post", return_value=resp)


class TestCloudinaryUpload:
    def test_upload_goes_to_cloudinary_signed(self, app, cloud_on):
        with app.app_context(), _mock_cloudinary() as post:
            path, error, public_id = save_upload(
                _upload_file(_png_bytes()),
                "photos", {"png", "jpg", "jpeg"},
                min_image_size=(100, 100))
        assert error is None
        assert path == CLOUD_URL
        assert public_id.startswith("meritly/photos/")
        # Signed request: api_key + signature, NO unsigned preset.
        args, kwargs = post.call_args
        assert "demo" in args[0]
        data = kwargs["data"]
        assert data["api_key"] == "123456789"
        assert "signature" in data
        assert "upload_preset" not in data

    def test_credentials_from_cloudinary_url(self, app, cloud_url_on):
        with app.app_context(), _mock_cloudinary() as post:
            path, error, _ = save_upload(
                _upload_file(_png_bytes()),
                "photos", {"png"}, min_image_size=(100, 100))
        assert error is None
        assert "demo" in post.call_args[0][0]
        assert post.call_args[1]["data"]["api_key"] == "123456789"

    def test_cloud_failure_returns_error_not_local_file(self, app, cloud_on):
        with app.app_context(), \
                mock.patch("app.utils.requests.post", side_effect=Exception("down")):
            path, error, pid = save_upload(_upload_file(_png_bytes()),
                                           "photos", {"png"},
                                           min_image_size=(100, 100))
        assert path is None and pid is None
        assert "cloud storage" in error.lower()

    def test_validation_still_runs_before_cloud(self, app, cloud_on):
        """A fake file must be rejected BEFORE any cloud call happens."""
        with app.app_context(), _mock_cloudinary() as post:
            path, error, pid = save_upload(_upload_file(b"\x89PNG\r\n\x1a\nGARBAGE"),
                                           "photos", {"png"},
                                           min_image_size=(100, 100))
        assert path is None and pid is None
        assert error
        post.assert_not_called()

    def test_local_fallback_without_config(self, app):
        """No cloud config -> file lands in static/uploads as before."""
        with app.app_context():
            path, error, pid = save_upload(_upload_file(_png_bytes()),
                                           "photos", {"png"},
                                           min_image_size=(100, 100))
        assert error is None
        assert pid is None
        assert path.startswith("uploads/photos/")


class TestFileUrl:
    def test_cloud_url_passes_through(self, app):
        with app.test_request_context("/"):
            assert file_url(CLOUD_URL) == CLOUD_URL

    def test_local_path_uses_static(self, app):
        with app.test_request_context("/"):
            assert file_url("uploads/photos/a.png") == "/static/uploads/photos/a.png"

    def test_empty_path(self, app):
        with app.test_request_context("/"):
            assert file_url("") == ""
            assert file_url(None) == ""


class TestDeleteUpload:
    def test_cloud_delete_without_keys_is_safe_noop(self, app):
        # No credentials -> returns immediately, no network call.
        with app.app_context(), mock.patch("app.utils.requests.post") as post:
            delete_upload(CLOUD_URL)
        post.assert_not_called()

    def test_cloud_delete_uses_public_id_when_given(self, app, cloud_on):
        """A stored public_id is used directly (no URL parsing needed)."""
        with app.app_context(), mock.patch("app.utils.requests.post") as post:
            delete_upload(CLOUD_URL, public_id="meritly/photos/abc123")
        # destroy is tried for image then raw resource types
        assert post.call_count == 2
        data = post.call_args_list[0][1]["data"]
        assert data["public_id"] == "meritly/photos/abc123"
        assert "signature" in data

    def test_local_delete_still_works(self, app):
        with app.app_context():
            delete_upload("")
            delete_upload(None)
            delete_upload("uploads/photos/nonexistent.png")  # no error
