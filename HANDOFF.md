# Handoff notes — Student Portfolio Management System

Project root: `D:\mini_project\Student-portfolio-management-system`
Stack: Flask 3 + Flask-SQLAlchemy + Flask-Login + WTForms, SQLite (`instance/app.db`),
Pillow/pypdf upload validation, optional WeasyPrint PDF, segno QR, Gemini text-help only.

## Status: all work complete, 144 tests passing

Latest verified: `.venv\Scripts\python -m pytest tests -q` → **144 passed**.

## Feature set already implemented

1. **Certificate/photo upload validation** — extension + magic bytes + Pillow
   (`verify()`, reopen, min 200x200 cert / 100x100 photo) + pypdf (unreadable,
   encrypted, 0-page rejected). Errors shown on the form; unsaved files never deleted.
2. **Certificate confirmation flow** — new uploads redirect to
   `templates/modules/cert_confirm.html` (image preview / embedded PDF, page count,
   Confirm / Re-upload POST, CSRF + ownership). `certifications.file_confirmed`
   gates resume + public portfolio output. Backward compat: rows with an existing
   file are marked confirmed by `ensure_schema()`.
3. **Safe schema upgrades** — `app/__init__.py::ensure_schema()` inspects SQLite
   and `ALTER TABLE ADD COLUMN`s missing columns (no data loss). Works on startup
   and `flask --app run init-db --reset`.
4. **Resume themes (24 total)** — `app/resume/themes.py::THEMES`.
   - `FEATURED_THEMES = ["it", "college", "modern", "bold"]` shown on `/resume/`.
   - 20 more gallery themes (`classic`, `minimal`, `executive`, `creative`, `tech`,
     `elegant`, `vibrant`, `corporate`, `artistic`, `startup`, `academic`, `sleek`,
     `colorblock`, `retro`, `pastel`, `forest`, `mono`, `magazine`, `blueprint`,
     `sunset`) browsable at `/resume/browse` (`templates/resume/browse.html`).
   - Gallery themes share `templates/resume/theme_custom.html` + own
     `static/css/resume_<key>.css`; accents via `--accent` CSS var.
   - Selecting on browse page → `/resume/?theme=<key>` → preview + PDF download.
5. **Portfolio themes (5)** — `app/portfolio/themes.py::PORTFOLIO_THEMES`
   (classic, editorial, dark_dev, sidebar, warm), templates in
   `templates/portfolio/themes/`, CSS in `static/css/portfolio_*.css`,
   shared `portfolio_shared.css` + `static/js/portfolio.js`. Public
   `/portfolio/<slug>` enforces private→404 for every theme; `/share` gallery +
   `/share/preview/<key>` (login required, own data) + `/share/template` POST.
6. **Render deployment** — `render.yaml` blueprint, `gunicorn` + `psycopg2-binary`
   in requirements, README deploy section. Caveat: free tier = ephemeral disk,
   SQLite + uploads lost on redeploy; Postgres via `DATABASE_URL` supported.

## Key files

- `app/resume/themes.py` — registry; add themes here only.
- `app/resume/engine.py` — `build_resume()` (DB-only, never LLM), `available_sections()`.
- `app/resume/routes.py` — `/`, `/browse`, `/preview`, `/download`, `/save-template`.
- `app/portfolio/themes.py` — `PORTFOLIO_THEMES` + `build_portfolio()`.
- `app/utils.py` — `valid_hex_color`, `slugify`, upload validation helpers.
- `app/__init__.py` — `create_app()`, `ensure_schema()`, blueprint registration.
- `templates/resume/generator.html` — NOTE: save-default `<form>` must stay a
  SIBLING of the GET options form (nested forms get dropped by browsers — this
  bug was already fixed once; don't reintroduce it).
- `tests/test_features.py` — feature tests; `RESUME_THEMES` derives from the
  registry so new themes are auto-tested.

## Commands (Windows, from project root)

```bat
.venv\Scripts\activate
pip install -r requirements.txt
python seed.py
.venv\Scripts\python -m pytest tests -q
python run.py
```

Demo logins (password `Demo@1234`): `seed_demo_priya@example.com`,
`seed_demo_arjun@example.com`.

## Known limitations / possible follow-ups

- Render free tier wipes `instance/app.db` and `static/uploads/` on redeploy —
  uploads still ephemeral even with Postgres. Consider persistent disk or
  object storage if uploads must survive.
- Gallery resume CSS files were generated from a shared skeleton (fonts are
  system stacks only — no webfonts, keeps WeasyPrint/PDF safe). If a design
  needs a unique layout (not just reskin), give it its own template file
  instead of `theme_custom.html`.
- `seed.py` demo credentials should be re-checked against README if changed.
