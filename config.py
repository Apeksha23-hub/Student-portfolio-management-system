"""
Central configuration for the app.

All secret or machine-specific values are read from the .env file
(loaded by python-dotenv) so nothing sensitive is hardcoded.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent

# Read key=value pairs from .env into os.environ (if the file exists).
load_dotenv(BASE_DIR / ".env")


class Config:
    """Default settings used when running the app normally."""

    SECRET_KEY = os.environ.get("SECRET_KEY") or "dev-only-insecure-key-change-me"

    # SQLite by default. Setting DATABASE_URL in .env swaps in MySQL etc.
    # as_posix() keeps the path valid on Windows (forward slashes).
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL") or (
        "sqlite:///" + (BASE_DIR / "instance" / "app.db").as_posix()
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # File uploads: 2 MB max request size, only these extensions allowed.
    MAX_CONTENT_LENGTH = 2 * 1024 * 1024
    UPLOAD_FOLDER = str(BASE_DIR / "static" / "uploads")
    ALLOWED_PHOTO_EXTENSIONS = {"jpg", "jpeg", "png"}
    ALLOWED_CERT_EXTENSIONS = {"pdf", "jpg", "jpeg", "png"}

    # "auto" = use WeasyPrint if it loads, else browser print. "browser" = always fallback.
    PDF_ENGINE = os.environ.get("PDF_ENGINE", "auto")

    # AI (Google Gemini free tier). Empty key = AI disabled, app still works.
    GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
    # "-latest" alias always points at a live model; pinned names like
    # gemini-2.5-flash get retired by Google and start returning 404.
    GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-flash-lite-latest")
    LLM_TIMEOUT = int(os.environ.get("LLM_TIMEOUT", "15"))
    AI_DAILY_LIMIT = int(os.environ.get("AI_DAILY_LIMIT", "20"))

    # Google sign-in (OAuth 2.0). Empty keys = button hidden, app still works.
    # Create credentials at console.cloud.google.com -> APIs & Services ->
    # Credentials -> OAuth client ID (Web). Redirect URI must match exactly,
    # e.g. http://localhost:5000/auth/google/callback
    GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
    GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
    # Optional override; defaults to url_for('auth.google_callback', _external=True)
    GOOGLE_REDIRECT_URI = os.environ.get("GOOGLE_REDIRECT_URI", "")

    # Outgoing email for password resets. Empty EMAIL_HOST = "console mode":
    # the reset link is printed to the server log instead of being emailed
    # (fine for local demos; set real SMTP values for production).
    EMAIL_HOST = os.environ.get("EMAIL_HOST", "")
    EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
    EMAIL_USER = os.environ.get("EMAIL_USER", "")
    EMAIL_PASSWORD = os.environ.get("EMAIL_PASSWORD", "")
    EMAIL_FROM = os.environ.get("EMAIL_FROM", "") or EMAIL_USER

    # Cloudinary cloud storage for uploaded photos/certificates (SIGNED
    # uploads with API key + secret — never an unsigned preset, which would
    # let anyone upload to your account). When credentials are set, uploads
    # go to Cloudinary and the DB stores the secure URL + public_id;
    # otherwise files stay in static/uploads (local/dev mode).
    # Easiest: paste the "API environment variable" from the Cloudinary
    # dashboard:  CLOUDINARY_URL=cloudinary://<key>:<secret>@<cloud>
    # Or set the three parts separately:
    CLOUDINARY_URL = os.environ.get("CLOUDINARY_URL", "")
    CLOUDINARY_CLOUD_NAME = os.environ.get("CLOUDINARY_CLOUD_NAME", "")
    CLOUDINARY_API_KEY = os.environ.get("CLOUDINARY_API_KEY", "")
    CLOUDINARY_API_SECRET = os.environ.get("CLOUDINARY_API_SECRET", "")


class TestConfig(Config):
    """Settings for automated tests: in-memory database, no CSRF tokens."""

    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    WTF_CSRF_ENABLED = False
    GEMINI_API_KEY = ""
    # Cloud storage is mocked in tests; never hit the real API.
    CLOUDINARY_URL = ""
    CLOUDINARY_CLOUD_NAME = ""
    CLOUDINARY_API_KEY = ""
    CLOUDINARY_API_SECRET = ""
