# Handoff notes — Student Portfolio Management System

Project root: `D:\mini_project\Student-portfolio-management-system`
Stack: Flask 3 + Flask-SQLAlchemy + Flask-Login + WTForms, SQLite (`instance/app.db`),
Pillow/pypdf upload validation, optional WeasyPrint PDF, segno QR, Gemini text-help only.

## Status: all work complete, 179 tests passing

Latest verified: `.venv\Scripts\python -m pytest tests -q` → **179 passed**.

## Latest change (2026-12-05): cloud storage + deployment

- **Cloudinary uploads (SIGNED)**: `save_upload()` sends files to Cloudinary
  with api_key+timestamp+SHA1 signature when credentials are configured —
  accepts `CLOUDINARY_URL=cloudinary://key:secret@cloud` or the three
  `CLOUDINARY_CLOUD_NAME/API_KEY/API_SECRET` vars. No unsigned presets.
  Validation (magic bytes, Pillow, pypdf) still runs BEFORE upload.
  Local `static/uploads` remains the dev/test fallback.
- **public_id stored in DB**: `profiles.photo_public_id` +
  `certifications.file_public_id` (added via ensure_schema) so cloud files
  can be deleted later; `delete_upload(path, public_id)` calls the signed
  destroy API (image + raw resource types), URL-parsing as fallback.
- **`file_url()`** Jinja global resolves cloud URLs vs local static paths;
  all templates + cert_confirm + resume photo_src handle both.
- **Certificates private**: `build_portfolio(include_cert_files=False)` on
  the public route hides uploaded cert files; owner views (/home, share
  preview) still show them.
- **TestConfig disables Cloudinary**; `tests/test_cloudinary.py` mocks
  `app.utils.requests.post` (signature, CLOUDINARY_URL parsing, deletes).
- **DEPLOYMENT.md**: step-by-step Render + Neon + Cloudinary guide.

## Latest change (2026-12-05): forgot password

- `/auth/forgot` (GET/POST) → same message for existing/unknown emails
  (no enumeration); `/auth/reset/<token>` sets a new password.
- Token = itsdangerous `URLSafeTimedSerializer(SECRET_KEY, salt="password-reset")`,
  1-hour expiry, stateless (no DB column).
- `_send_reset_email()`: SMTP via `EMAIL_HOST/PORT/USER/PASSWORD/FROM` env vars;
  empty host = console mode (link printed to server log for local demo).
- `tests/test_password_reset.py`: 9 tests, sender mocked.

## Latest change (2026-12-04): Google OAuth sign-in

- `/auth/google` → Google consent screen; `/auth/google/callback` → state-CSRF
  check, code exchange, userinfo fetch, link-or-create account.
- `users.google_id` column (auto-migrated via `_EXTRA_COLUMNS`); Google users
  get a random unusable password hash. Verified Google email required; same
  email links `google_id` to the existing password account.
- Button on login/register pages only when `GOOGLE_CLIENT_ID` +
  `GOOGLE_CLIENT_SECRET` set (context processor `google_oauth`).
- `tests/test_google.py`: 11 tests, Google HTTP mocked via `_fetch_google_user`.

## Routing model (2026-12-02, second pass)

- `/` is ALWAYS the public marketing home page (guests and logged-in users).
- `/home` (login_required, `main.home_portfolio`) is the student's own home:
  saved portfolio theme + injected app nav bar (`_user_nav.html`: Home,
  Dashboard, Profile, Resume, Logout POST) + Share FAB (`_share_fab.html`).
  Empty profiles get placeholder text via `build_portfolio(placeholder=True)`.
- Login/register land on `/home` by default (`?next=` still respected);
  base.html "Home" nav link points to `/home` when authenticated.
- `portfolio_html()` accepts `inject_top` (after `<body>`) and
  `inject_before_body` (before `</body>`) for these additions — theme
  templates stay untouched.

## Latest change (2026-12-02): home-page portfolio + palette refresh + dashboard share

- **Palettes**: `classic` → berry/mauve/petal/butter (#601D49 #BD5579 #EA9D9D
  #FFEBB8, custom Tailwind scales `brand`/`mauve`/`petal`/`butter` in
  classic.html + portfolio_classic.css); `editorial` → sage/green
  (#9CB080 #618764 #2B5748 #273338); `sidebar` → cream/olive
  (#F6F0D7 #C5D89D #9CAB84 #89986D, accent #5F6B45 derived darker for contrast).
  `dark_dev` and `warm` untouched.
- **Home page**: `main.home()` renders the logged-in student's saved portfolio
  theme via `portfolio_html()` (app/portfolio/routes.py); guests get home.html.
  `_portfolio_is_empty()` detects fresh accounts → `build_portfolio(placeholder=True)`
  fills EMPTY sections with sample text + `_HeadlineProxy` for headline.
  Share FAB injected before `</body>` via `templates/portfolio/_share_fab.html`
  (uses `var(--accent, #2F5D4C)` fallback).
- **Dashboard share section**: `/dashboard#share` contains visibility toggle,
  link+copy, QR, template gallery — `templates/portfolio/_share_panel.html`
  included by dashboard.html; data from `share_context()` in portfolio/routes.
  `/share` is POST-only now (visibility toggle → redirect dashboard#share);
  GET returns 405. `templates/portfolio/share.html` deleted; nav "Share" link removed.
- `build_portfolio(user, placeholder=False)` — placeholder fills only EMPTY
  sections; stats/nav now derive from displayed data.
- **Dark mode removed** from classic/editorial/sidebar: no `dark:` classes,
  no `html[data-theme="dark"]` CSS, no `.pf-theme-toggle` button (dark_dev
  and warm keep their toggle — untouched per request). Palettes are now the
  actual surfaces: editorial bg sage-paper #EDF0DC + #9CB080 arch + #618764/
  #2B5748 accents; sidebar cream #F6F0D7 + olive #89986D panel + #C5D89D/
  #9CAB84 fills; classic berry gradient hero/contact.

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
   `/portfolio/<slug>` enforces private→404 for every theme; template gallery +
   link/QR/visibility live at `/dashboard#share`; `/share/preview/<key>`
   (login required, own data) + POST `/share/template` + POST `/share` (toggle).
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
