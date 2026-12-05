# Deploying MERITLY to Render (free tier)

Step-by-step guide. Goal: the site stays online 24/7 and **user data is never
lost** — the database lives in Neon (Postgres) and uploaded files live in
Cloudinary.

---

## What you need (all free)

| Service | Purpose | Cost |
|---|---|---|
| [Render](https://render.com) | Hosts the web app | Free |
| [Neon](https://neon.tech) | Postgres database (survives redeploys) | Free |
| [Cloudinary](https://cloudinary.com) | Photo + certificate file storage | Free |
| GitHub | Your code is already there | Free |

> Why not keep SQLite/uploads on Render? Render's free disk is **ephemeral** —
> every redeploy or restart wipes it. The database and files must live in the
> cloud. (Storing files *in* the database is possible but bad practice — it
> bloats backups and slows queries, so we use object storage instead.)

---

## Step 1 — Create the Neon database

1. Go to https://neon.tech and sign up (GitHub login works).
2. Click **New Project** → name it `meritly` → pick the free plan → **Create**.
3. On the project dashboard, copy the **connection string** — it looks like:
   ```
   postgresql://user:password@ep-xxx.us-east-2.aws.neon.tech/neondb?sslmode=require
   ```
   Keep it somewhere safe — it contains the password.

## Step 2 — Create the Cloudinary storage

1. Go to https://cloudinary.com and sign up (free).
2. On the Dashboard, copy the **API environment variable** — it looks like:
   ```
   CLOUDINARY_URL=cloudinary://123456789012345:AbCdEfGhIjKlMnOpQrStUvWxYz@dabc123xyz
   ```
   This single variable contains your cloud name, API key **and** API secret.
   Uploads are **signed** with it — only your server can push files, so
   nobody else can upload to your account. Keep it secret; never commit it.

   > Alternative: set `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY` and
   > `CLOUDINARY_API_SECRET` as three separate env vars instead.

## Step 3 — Deploy on Render

1. Go to https://render.com → sign up → **New + → Blueprint**.
2. Connect your GitHub account and pick the
   `Student-portfolio-management-system` repo.
3. Render reads `render.yaml` and shows the service `student-portfolio`.
   Click **Apply**.
4. Wait for the build (~2–4 minutes). The site will be live at
   `https://student-portfolio.onrender.com` (or whatever name Render assigns).

## Step 4 — Add environment variables on Render

Render dashboard → your service → **Environment** → add these:

| Key | Value |
|---|---|
| `DATABASE_URL` | The Neon connection string from Step 1 |
| `CLOUDINARY_URL` | The `cloudinary://...` string from Step 2 *(or the three `CLOUDINARY_*` parts below)* |
| `GOOGLE_CLIENT_ID` | *(optional)* for Google sign-in |
| `GOOGLE_CLIENT_SECRET` | *(optional)* for Google sign-in |
| `GOOGLE_REDIRECT_URI` | `https://<your-app>.onrender.com/auth/google/callback` |
| `GEMINI_API_KEY` | *(optional)* for AI text polish |
| `GEMINI_MODEL` | *(optional)* default `gemini-flash-lite-latest` — use a `-latest` alias, pinned names get retired |

`SECRET_KEY` and `PDF_ENGINE` are already set by `render.yaml`
(`generateValue: true` / `browser`).

After saving, Render **restarts the service automatically**.

## Step 5 — Verify everything works

1. Open your Render URL → register a new account → fill the profile.
2. Upload a profile photo and a certificate → confirm the file.
3. Check the photo `<img>` URL in the browser: it should point to
   `res.cloudinary.com` (not `/static/uploads/...`).
4. Make the portfolio public, open the link in an incognito window —
   it should render with your data.
5. Redeploy (Render dashboard → **Manual Deploy → Deploy latest commit**) —
   your data and uploads must still be there. This is the whole point.

## Step 6 — (Optional) Enable Google sign-in on the live site

1. Google Cloud Console → Credentials → your OAuth client → add redirect URI:
   `https://<your-app>.onrender.com/auth/google/callback`
2. Set `GOOGLE_REDIRECT_URI` to that same URL in Render env vars.

## Step 7 — (Optional) Real password-reset emails

Set SMTP values in Render env vars (`EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USER`,
`EMAIL_PASSWORD`, `EMAIL_FROM`). Without them, reset links are printed to the
Render logs (dashboard → **Logs**) instead of being emailed.

---

## Keeping it free forever

- **Render free**: spins down after ~15 min idle (cold start ~30 s on first
  visit). Acceptable for a demo; upgrade to a paid instance to keep it warm.
- **Neon free**: 0.5 GB storage, autosuspends when idle — plenty for this app.
- **Cloudinary free**: 25 GB storage + 25 GB bandwidth/month — plenty for
  student uploads.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Site shows SQLite errors / `no such table` | `DATABASE_URL` not set or wrong — check Render env vars, redeploy |
| Upload fails with "cloud storage failed" | Check `CLOUDINARY_URL` is complete (`cloudinary://key:secret@cloud`) — uploads are signed, no preset needed |
| Photos broken on portfolio | Old local uploads are gone after redeploy — re-upload them once |
| Google button missing | `GOOGLE_CLIENT_ID`/`SECRET` empty or `GOOGLE_REDIRECT_URI` mismatch |
