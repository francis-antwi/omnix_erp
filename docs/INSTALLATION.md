# Installation

## Requirements

- Python 3.12 (3.12.x; other versions are not tested)
- pip 23+
- Optional for production: PostgreSQL 14+ (or Neon), Redis 6+, Docker 24+ / Docker Compose v2, Node is **not** required (assets load from CDN)

## 1. Get the code and create a virtual environment

```bash
python3.12 -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
```

## 2. Install dependencies

```bash
pip install -r requirements.txt          # runtime
pip install -r requirements-dev.txt      # optional: pytest, pytest-django, flake8
pip check
```

All runtime versions are pinned in `requirements.txt` (Django 5.2.x LTS, DRF 3.18.x, Channels 4.x, Celery 5.7, psycopg 3.3, Cloudinary SDK, ReportLab, openpyxl, pyotp, simplejwt, drf-spectacular, ...).

## 3. Configure the environment

```bash
cp .env.example .env
```

Defaults work for local development with SQLite (`DATABASE_URL=sqlite:///db.sqlite3`), console email and local file storage. For real use, set at least:

- `DJANGO_SECRET_KEY`: long random string (`python -c "import secrets; print(secrets.token_urlsafe(50))"`)
- `FIELD_ENCRYPTION_KEY`: Fernet key (`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`). Keep it safe: encrypted credentials (TOTP secrets, integration credentials, webhook secrets) cannot be read without it.
- `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, `SITE_URL`
- Optional: `DATABASE_URL`, `REDIS_URL`, `CLOUDINARY_URL`, SMTP, SMS, WhatsApp, AI variables (see `.env.example`)

`manage.py` and `config/asgi.py` load `.env` automatically through `config/env.py` (no extra package needed). Real environment variables override `.env`.

## 4. Database

```bash
python manage.py migrate
```

Migrations exist for every app that owns models. Tables for `core`, `dashboard`, `analytics` and `api` are not needed (no models).

## 5. Create data

- **Web registration** (recommended): run the server, open `/accounts/register/`, and create a company account. This creates the Company, the Administrator user, the 14 default roles, a head-office branch, the current fiscal year, a default warehouse `WH-001`, the standard chart of accounts and a site-setting row.
- **Django superuser** (optional, for `/admin/`): `python manage.py createsuperuser`. A superuser has no company by default; select a company with the `X-Company-ID` header (API) or by assigning one in the admin. For normal work, give the superuser a company and role.

## 6. Static files and server

Development:

```bash
python manage.py runserver 0.0.0.0:8000
```

Production (see `docs/DEPLOYMENT.md`):

```bash
python manage.py collectstatic --noinput
daphne -b 0.0.0.0 -p 8000 config.asgi:application
```

## 7. Background services (optional in development)

With `REDIS_URL` set, run Celery workers for notifications, low-stock checks and scheduled reports:

```bash
celery -A config worker -l info
celery -A config beat -l info
```

In development without Redis, `CELERY_TASK_ALWAYS_EAGER=True` makes tasks run inline. Reminders to run periodically (Celery beat schedule or cron):

- `apps.notifications.tasks.deliver_queued`
- `apps.inventory.tasks.check_low_stock`
- `apps.reports.tasks.run_due_schedules`
- `apps.core.tasks.ping` (connectivity check)

## 8. Verify

```bash
curl -s http://localhost:8000/healthz          # {"status": "ok", ...}
python manage.py test apps --settings=config.settings.test
```
