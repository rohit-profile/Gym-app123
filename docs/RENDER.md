# Deploy on Render (from GitHub)

## Know this first (free plan facts)
| Item | On the free plan | What the app does |
|---|---|---|
| Disk | Wiped on every restart or deploy | Photos and logos are stored in the database, not on disk |
| Sleep | The site sleeps after 15 minutes without visitors (about 1 minute to wake) | Point a free monitor such as UptimeRobot at `/healthz/` every 5 minutes to keep it awake |
| Database | **A free Postgres database expires after 30 days** and is deleted 14 days later | See "Keeping your data safe" |
| Shell | Not available | The owner login is created from environment variables |

For a real gym use Render's paid Postgres, or a free Neon.tech Postgres (paste its connection link into `DATABASE_URL`).

## Steps
1. Upload this whole folder to a **private** GitHub repository (never upload `.env` or `db.sqlite3`; `.gitignore` already skips them).
2. On render.com: **New +** → **Blueprint** → choose your repo. Render reads `render.yaml`.
3. When asked, enter `ADMIN_USERNAME` (for example `rohit`) and `ADMIN_PASSWORD` (at least 6 characters), then press **Apply**.
4. The build takes 5 to 8 minutes. You get an address like `https://rohit-gym-xxxx.onrender.com`.
5. Open it and **Sign in** with that Login ID and Password. Afterwards delete `ADMIN_PASSWORD` from the Render dashboard; it is no longer needed.
6. Settings → Gym profile: enter name, logo, address. Settings → Integrations: connect WhatsApp and Google Sheet.

Without the Blueprint: New + → Web Service, Build command `bash build.sh`, Start command `gunicorn config.wsgi:application -c gunicorn.conf.py`,
and environment variables `DATABASE_URL`, `DJANGO_SECRET_KEY` (any long random text), `ADMIN_USERNAME`, `ADMIN_PASSWORD`.

## Keeping your data safe
- Settings → Backup & more → **Download backup** every week (one zip with all data and photos).
- If the free database expires, create a new one, change `DATABASE_URL`, and restore the zip with `python manage.py restore <file>`.

## Custom domain
Add the domain in Render, then set the `SITE_URL` variable to it (QR codes use this address).

## What was tested
Migrations, 71 automated tests, gunicorn, the health check and the HTTPS redirect were run against Postgres 16. A real Render account was not available here, so
if the first deploy shows an error, send the last lines of the Render Logs.
