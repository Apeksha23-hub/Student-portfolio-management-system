"""
Application factory.

create_app() builds the Flask app, connects the extensions (database,
login manager, CSRF protection) and registers every blueprint.
Using a factory lets tests create a fresh app with a test config.
"""
import os
import sqlite3
from datetime import date

import click
from flask import Flask
from flask_login import LoginManager
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import CSRFProtect
from sqlalchemy import event
from sqlalchemy.engine import Engine

from config import Config

# Extensions are created here without an app, then bound in create_app().
db = SQLAlchemy()
login_manager = LoginManager()
csrf = CSRFProtect()


@event.listens_for(Engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection, connection_record):
    """SQLite ignores ON DELETE CASCADE unless foreign keys are switched on."""
    if isinstance(dbapi_connection, sqlite3.Connection):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def create_app(config_class=Config):
    # templates/ and static/ live in the project root, next to the app/ package.
    app = Flask(__name__, template_folder="../templates", static_folder="../static")
    app.config.from_object(config_class)

    # Make sure the folders for the SQLite file and uploads exist.
    os.makedirs(app.instance_path, exist_ok=True)
    for sub in ("photos", "certificates"):
        os.makedirs(os.path.join(app.config["UPLOAD_FOLDER"], sub), exist_ok=True)

    db.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"  # where @login_required redirects
    login_manager.login_message_category = "info"

    # Import models so SQLAlchemy knows about every table.
    from app import models  # noqa: F401

    # Register blueprints (one per feature area).
    from app.auth import bp as auth_bp
    from app.main import bp as main_bp
    from app.profile import bp as profile_bp
    from app.resume import bp as resume_bp
    from app.ai import bp as ai_bp
    from app.portfolio import bp as portfolio_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp, url_prefix="/auth")
    app.register_blueprint(profile_bp, url_prefix="/profile")
    app.register_blueprint(resume_bp, url_prefix="/resume")
    app.register_blueprint(ai_bp, url_prefix="/ai")
    app.register_blueprint(portfolio_bp)

    # Jinja filters used by several templates.
    from app.utils import date_range, file_url, month_year, pretty_url

    app.jinja_env.filters["month_year"] = month_year
    app.jinja_env.filters["pretty_url"] = pretty_url
    app.jinja_env.globals["date_range"] = date_range
    app.jinja_env.globals["file_url"] = file_url

    # Create any missing tables, then add any missing columns to older
    # databases (SQLite has no migrations; ALTER TABLE keeps existing data).
    with app.app_context():
        db.create_all()
        ensure_schema(db.engine)
        # Startup sanity check: is cloud storage actually configured?
        # (Values are never logged, only whether they parsed.)
        from app.utils import _cloudinary_enabled
        app.logger.info("Cloudinary storage: %s",
                        "enabled" if _cloudinary_enabled()
                        else "local static/uploads (no credentials)")

    @app.context_processor
    def inject_globals():
        # Values available in every template.
        return {
            "now_year": date.today().year,
            # Show the "Continue with Google" button only when OAuth is set up.
            "google_oauth": bool(
                app.config.get("GOOGLE_CLIENT_ID")
                and app.config.get("GOOGLE_CLIENT_SECRET")
            ),
        }

    register_cli_commands(app)
    return app


# Columns added after the first release. ensure_schema() adds any that are
# missing from an existing SQLite database so old data is never lost.
_EXTRA_COLUMNS = {
    "users": {
        "google_id": "VARCHAR(64)",
    },
    "profiles": {
        "resume_template": "VARCHAR(80) NOT NULL DEFAULT 'it'",
        "resume_accent": "VARCHAR(7) NOT NULL DEFAULT ''",
        "portfolio_template": "VARCHAR(80) NOT NULL DEFAULT 'classic'",
        "portfolio_accent": "VARCHAR(7) NOT NULL DEFAULT ''",
        "photo_public_id": "VARCHAR(255)",
    },
    "certifications": {
        "file_confirmed": "BOOLEAN NOT NULL DEFAULT 0",
        "file_public_id": "VARCHAR(255)",
    },
}


def ensure_schema(engine):
    """
    Tiny, safe "migration" for SQLite databases created before the template
    columns existed. For every table it checks PRAGMA table_info and runs
    ALTER TABLE ... ADD COLUMN only for columns that are missing. It never
    drops or rewrites data. Certificates that already had a file are marked
    confirmed so existing resumes keep showing them.
    """
    from sqlalchemy import text

    if engine.dialect.name != "sqlite":
        return  # ALTER TABLE syntax is SQLite-specific; other DBs need a real migration tool
    with engine.connect() as conn:
        # Only touch tables that actually exist (partial/old DBs are skipped).
        existing_tables = {row[0] for row in conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='table'"))}
        for table, columns in _EXTRA_COLUMNS.items():
            if table not in existing_tables:
                continue
            existing = {row[1] for row in conn.execute(text(f"PRAGMA table_info({table})"))}
            for name, ddl in columns.items():
                if name not in existing:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))
                    print(f"[db] Added missing column {table}.{name}")
        # Old uploads predate the confirm step: treat them as confirmed.
        if "certifications" in existing_tables:
            conn.execute(text(
                "UPDATE certifications SET file_confirmed = 1 "
                "WHERE file_path IS NOT NULL AND file_confirmed = 0"
            ))
        conn.commit()


def register_cli_commands(app):
    @app.cli.command("init-db")
    @click.option("--reset", is_flag=True, help="Drop all tables first (deletes data!).")
    def init_db(reset):
        """Create the database tables. Usage: flask --app run init-db [--reset]"""
        if reset:
            db.drop_all()
            click.echo("Dropped all tables.")
        db.create_all()
        with app.app_context():
            ensure_schema(db.engine)
        click.echo("Database tables are ready.")
