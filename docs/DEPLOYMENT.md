# Running it for real
> Redis and Celery are optional now: without `REDIS_URL` the app runs its own scheduler. Redis is only for a bigger, separate-worker setup. For Render see `docs/RENDER.md`.


You need: the web app, **Redis**, a **Celery worker**, **Celery Beat**, and **HTTPS** with a
domain name. HTTPS is required for the phone camera scanner and the WhatsApp webhook.

## Docker (Linux server)
```bash
cp .env.example .env      # fill in, see below
mkdir -p credentials
docker compose up -d --build
docker compose exec web python manage.py createsuperuser
```
The web app listens on `127.0.0.1:8000`. Put Caddy or Nginx in front for HTTPS. A complete
Caddyfile is just:
```
gym.example.com {
    reverse_proxy 127.0.0.1:8000
}
```

Production `.env` values:
```
DJANGO_SECRET_KEY=<long random string>
DJANGO_DEBUG=0
DJANGO_ALLOWED_HOSTS=gym.example.com
DJANGO_CSRF_TRUSTED_ORIGINS=https://gym.example.com
SITE_URL=https://gym.example.com
SECURE_COOKIES=1
TRUST_PROXY=1
```
Set `TRUST_PROXY=1` only when a proxy really sits in front.

## Without Docker (Linux)
```bash
pip install -r requirements.txt
python manage.py migrate && python manage.py setup_gym
python manage.py collectstatic --noinput
gunicorn config.wsgi -b 127.0.0.1:8000 --workers 3
celery -A config worker -l info
celery -A config beat -l info          # run exactly one Beat
```
Run each under systemd (or similar) so they restart after a reboot.

## Windows server
Use Redis through Docker, WSL or Memurai, then:
```
waitress-serve --listen=127.0.0.1:8000 config.wsgi:application
celery -A config worker -l info --pool=solo
celery -A config beat -l info
```
For a single gym PC without Redis, `python manage.py run_automations --loop` replaces the worker
and Beat. It checks every 20 seconds, so checkout is recorded at the exact scheduled time but may
appear a few seconds later. Don't run it together with Celery.

## How automatic checkout survives problems
The scheduled checkout time is stored in the database. A Celery task closes the visit on time; a
sweep every 30 seconds closes anything missed because of a restart or lost queue. Either way the
recorded checkout is exactly check-in + 60 minutes.

## Daily care
- Schedule `python manage.py backup` daily and copy the zip off the server.
- SQLite suits one gym. For heavier use set `POSTGRES_DB`, `POSTGRES_USER`,
  `POSTGRES_PASSWORD`, `POSTGRES_HOST` and `pip install "psycopg[binary]"` (not tested here).
- Update packages from time to time and run the tests.
