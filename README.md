# Omnix

A complete, multi-tenant ERP system built with Python 3.12, Django 5.2 LTS, Django REST Framework, Channels (WebSockets), Celery, Redis, Bootstrap 5, HTMX, Chart.js and DataTables. It covers **31 Django apps** with real, end-to-end business logic: accounting, sales, POS, inventory, procurement, payroll, HR, CRM, helpdesk, projects, assets, fleet, visitors, documents, messaging, notifications, calendar, reports, analytics with an AI assistant adapter and integrations/webhooks.

## Features

- **Multi-tenancy**: every business record belongs to a company (`TenantModel`); managers, middleware, forms and the REST API enforce company isolation. Superusers can switch company with the `X-Company-ID` header or the `active_company_id` session key.
- **Authentication & security**: email login with lockout (`LOGIN_MAX_FAILURES`), self-hosted arithmetic CAPTCHA after repeated failures, remember-me sessions, idle session timeout, device tracking and revocation, session revocation, TOTP two-factor authentication with QR code, email verification, password reset, JWT access/refresh tokens with blacklist rotation.
- **RBAC**: 14 built-in roles (`core.permissions.DEFAULT_ROLE_PERMISSIONS`) with `<app>.<view|create|update|delete>` codenames, `*` and `<app>.*` wildcards. Enforced on web views, generic CRUD screens, the REST API and navigation menus.
- **Double-entry accounting**: seeded chart of accounts; every business document posts a balanced journal (sales invoices, customer payments, credit notes, GRNs, vendor payments, payroll, expenses, asset depreciation/maintenance, POS sales). Trial balance, profit & loss, balance sheet, cash flow and budget vs actual reports.
- **Operations**: quotations → orders → invoices → payments → credit notes; POS terminal with sessions and change calculation; purchase orders → goods received notes → vendor payments → supplier ratings; inventory with FEFO issue, transfers, batches/expiry, valuation, low-stock alerts and printable Code128+QR labels; payroll with tax brackets, allowances, overtime, bonuses, loans, bank transfer file and printable payslips.
- **Workplace**: HR (employees, departments, attendance, leave, appraisals, training, recruitment), projects with Kanban/Gantt data, helpdesk with SLAs and replies, fixed-asset assignments/maintenance/depreciation, fleet (vehicles, trips, fuel, maintenance), visitor management with QR passes, versioned documents with Cloudinary signed URLs or local storage, real-time team chat (Channels WebSockets + typing + read receipts) and multi-channel notifications (in-app, email, SMS, WhatsApp, push) with delivery logs.
- **Data & insights**: calendar aggregating events, holidays, approved leave and project deadlines; CSV/Excel/PDF report builder and module exports; scheduled email reports via Celery beat; analytics KPIs, moving-average and linear-regression sales forecasting, inventory demand forecast, expense and HR analysis, rule-based insights; AI assistant with a deterministic local statistical engine and an OpenAI-compatible provider adapter (`AI_API_KEY`); natural-language smart search.
- **Integrations**: encrypted credential store (Fernet), HMAC-SHA256 signed outbound webhooks with delivery logs, and incoming CRM email open-tracking pixel.
- **UI**: responsive premium light/dark theme (Bootstrap 5.3, Bootstrap Icons, Chart.js, DataTables, HTMX, vanilla JS), sidebar navigation generated from the module registry, global search, toast messages, drag-and-drop uploads.
- **REST API**: full `/api/v1/` CRUD for every module through DRF routers, JWT auth, filtering/search/ordering, pagination, throttling, consistent error format, and OpenAPI docs at `/api/docs/` and `/api/redoc/` (schema at `/api/schema/`).
- **DevOps**: pinned requirements, `.env.example`, Dockerfile, docker-compose (PostgreSQL, Redis, web, Celery worker, Celery beat, Nginx), entrypoint, GitHub Actions CI (lint, tests, Docker build), `/healthz` probe, Celery ping task.

## Project layout

```
apps/                31 Django apps (see apps/ below)
config/              settings/{base,development,production,test}.py, urls.py, asgi.py, wsgi.py, celery.py, env.py
templates/           base, auth, core CRUD and app-specific pages
static/              css/app.css, js/app.js
docs/                installation, upgrade, troubleshooting, deployment, API, database, ER diagram, schema.sql
nginx/nginx.conf     reverse proxy config
Dockerfile, docker-compose.yml, entrypoint.sh
requirements.txt     pinned runtime dependencies
requirements-dev.txt lint/test extras
```

Apps: `accounts, core, dashboard, company, hr, payroll, crm, customers, suppliers, inventory, warehouse, procurement, accounting, finance, sales, pos, projects, helpdesk, assets, fleet, visitors, documents, reports, analytics, notifications, messaging, calendar, siteconfig, api, audit, integrations`.

## Quick start (development)

```bash
python3.12 -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env            # SQLite works out of the box; edit as needed
python manage.py migrate
python manage.py runserver 0.0.0.0:8000
```

Open http://localhost:8000/ and choose **Create a company account**. Registration creates your company, makes you Administrator, seeds the chart of accounts, a main warehouse, the current fiscal year and site settings. Then build invoices, stock and payroll from the sidebar.

Useful commands:

```bash
python manage.py check
python manage.py test apps --settings=config.settings.test
flake8 apps config
python manage.py collectstatic --noinput
celery -A config worker -l info
celery -A config beat -l info
```

## Run with Docker

```bash
cp .env.example .env   # set DJANGO_SECRET_KEY, FIELD_ENCRYPTION_KEY, allowed hosts, etc.
docker compose up --build -d
docker compose exec web python manage.py createsuperuser   # optional Django admin user
```

Services: `web` (Daphne ASGI on port 8000, migrations + collectstatic at start), `worker` (Celery), `beat` (database scheduler), `db` (PostgreSQL 16), `redis` (Redis 7), `nginx` (port 80). See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Testing

```bash
.venv/bin/python manage.py test apps --settings=config.settings.test --verbosity=1
```

The suite uses SQLite in memory, locmem cache, in-memory channel layer, eager Celery, locmem email and in-memory storage. Last local run: **134 tests passed** (`OK`), `manage.py check` clean, `flake8 apps config` clean. See the final section for what was and was not verified.

## Documentation

- [Installation](docs/INSTALLATION.md)
- [Upgrade guide](docs/UPGRADE.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)
- [Deployment](docs/DEPLOYMENT.md)
- [API reference](docs/API.md)
- [Database & ER diagram](docs/DATABASE.md) ([er_diagram.mmd](docs/er_diagram.mmd), generated [schema.sql](docs/schema.sql))

## Credentials and external services you must supply

Everything works with local defaults (SQLite, console email/SMS, local media, local AI engine). For production or external delivery, set these environment variables:

| Service | Variables | Notes |
| --- | --- | --- |
| PostgreSQL / Neon | `DATABASE_URL` | e.g. `postgresql://user:pass@host/db?sslmode=require` |
| Cloudinary | `CLOUDINARY_URL` | enables signed-URL storage for documents, avatars, photos |
| SMTP email | `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL`, `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend` | verification, reset, notifications, scheduled reports |
| SMS | `SMS_PROVIDER=http`, `SMS_GATEWAY_URL`, `SMS_API_KEY`, `SMS_SENDER_ID` | console outbox is used otherwise |
| WhatsApp (Meta Cloud API) | `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID` | console outbox is used otherwise |
| AI model | `AI_PROVIDER=openai`, `AI_API_KEY`, `AI_BASE_URL`, `AI_MODEL` | local statistical answers are used when unset |
| Redis / Celery | `REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND` | required in production for Channels and background tasks |
| Security | `DJANGO_SECRET_KEY`, `FIELD_ENCRYPTION_KEY`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS` | `FIELD_ENCRYPTION_KEY` must stay stable: it decrypts stored credentials |
