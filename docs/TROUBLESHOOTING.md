# Troubleshooting

## Startup and configuration

**`django.core.exceptions.ImproperlyConfigured: Set the DJANGO_SETTINGS_MODULE`**
Run `manage.py` from the project root with the bundled virtualenv. If you use `django-admin`, prefix the command: `DJANGO_SETTINGS_MODULE=config.settings.development django-admin ...`.

**`RuntimeError: DJANGO_SECRET_KEY must be set to a strong secret in production`**
`config.settings.production` refuses the default key. Set a real `DJANGO_SECRET_KEY` (not starting with `dev-`).

**`DisallowedHost` / CSRF verification failed (403) behind a proxy or domain**
Add the domain to `DJANGO_ALLOWED_HOSTS` and `https://your-domain` to `DJANGO_CSRF_TRUSTED_ORIGINS`. Nginx must send `X-Forwarded-Proto https` (the bundled `nginx/nginx.conf` does).

**WebSocket chat or notifications do not connect**
- In development, Channels uses the in-memory layer (single process only) and Daphne serves HTTP + WebSocket: run `python manage.py runserver` (Daphne is the first installed app) or `daphne config.asgi:application`.
- In production, set `REDIS_URL` so `channels_redis` is used. Confirm Redis is reachable and that Nginx has the `Upgrade`/`Connection` headers for `/ws/` (see `nginx/nginx.conf`).
- Behind HTTPS/WSS, mixed-content or certificate errors show in the browser console. `AllowedHostsOriginValidator` rejects WebSocket origins that are not in `DJANGO_ALLOWED_HOSTS`.

**`/healthz` returns 503 with `"database": "error"`**
The database is unreachable. Check `DATABASE_URL`, credentials, firewall and that the database is running (`docker compose ps`). Neon requires `?sslmode=require`.

**Static files missing in production (CSS/JS 404)**
Run `python manage.py collectstatic --noinput`. With `DEBUG=False` and production settings WhiteNoise serves from `staticfiles/` using the manifest storage; an entrypoint runs collectstatic on start. If a template references a missing asset you get `ValueError: Missing staticfiles manifest entry` — check the `static/` folder and re-run collectstatic.

## Login and account access

**Login asks for a CAPTCHA**
After `CAPTCHA_AFTER_FAILURES` (default 3) failed attempts from the same IP or for the same email, a simple addition question appears. Solve it; tokens are single use and expire after 5 minutes.

**`Account temporarily locked`**
After `LOGIN_MAX_FAILURES` (default 5) failures the account locks for `LOGIN_LOCKOUT_MINUTES` (15). Wait, or clear it in the Django admin (`failed_login_count=0`, `locked_until=null`) or via shell.

**User sees "You do not have permission to access this page"**
The role permissions do not include the codename (for example `sales.view`). Edit the role in *Team Members → Roles* (`permissions` list) or use an Administrator. Wildcards `*` and `<app>.*` are supported.

**"No active company" page on the dashboard**
- Regular users need `user.company` set. An Administrator creates them inside a company from *Team Members*.
- Superusers have no company by default; open `/admin/` and set the user's company, or use `/api/` with the `X-Company-ID` header. After assigning, sign in again.

**Password reset email not received**
Development uses the console email backend: the message prints in the server terminal. Production needs SMTP variables and `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`. Check spam and `DEFAULT_FROM_EMAIL`.

**2FA code rejected**
Ensure the phone clock is correct (TOTP is time based), scan the current QR code, and use the 6-digit code. If the device is lost, an administrator can disable 2FA on the user in the admin. Changing `FIELD_ENCRYPTION_KEY` invalidates stored TOTP secrets — reset 2FA and enroll again.

## Business logic

**"Insufficient stock for X in Y"**
Posting a sales invoice or POS checkout issues stock from the invoice/POS warehouse. Receive stock first (purchase order GRN, stock move via API, or opening stock) or remove the warehouse from the invoice. Issue follows FEFO (earliest expiry first).

**"Add at least one item before posting"**
Draft documents need lines. Sales detail pages have an "Add a line" form; purchase orders take lines through the API `/api/v1/procurement/purchase-orders/` item endpoints or admin.

**Journal is unbalanced / trial balance not balanced**
Every posting service checks debits = credits and rolls back on error (`UnbalancedJournalError`). If you see unbalanced data, someone created a journal through the Django admin or raw SQL; inspect `/accounting/journal-entries/` and `/accounting/reports/trial-balance/`.

**Scheduled report emails are not sent**
Celery beat must run with the database scheduler (`celery -A config beat -l info --scheduler django_celery_beat.schedulers:DatabaseScheduler`) and a periodic task for `apps.reports.tasks.run_due_schedules` must exist (create it in the admin or your scheduler). SMTP must be configured. You can test a schedule immediately from its detail page ("Run now" is available through the API `POST /api/v1/reports/schedules/<id>/run/`).

**Documents fail to upload**
Allowed size is `MAX_UPLOAD_SIZE_MB` (default 25 MB) and only safe document and image extensions are accepted. With `CLOUDINARY_URL` set, files go to Cloudinary; check the URL and internet access from the server. Without it, files go to `media/`.

**AI assistant gives generic answers**
Without `AI_API_KEY` the assistant uses the local deterministic engine (no language model). It answers about revenue, profit, expenses, cash, receivables, payables, inventory, forecasts, HR and tickets from live data. Set `AI_PROVIDER=openai`, `AI_API_KEY`, `AI_BASE_URL`, `AI_MODEL` for an OpenAI-compatible model; on provider errors it falls back to the local answer.

## Tests and tooling

**`makemigrations` says "No changes detected"**
Django only auto-detects apps that already have a `migrations` package when no app label is given. Pass app labels explicitly: `python manage.py makemigrations sales inventory ...`.

**Tests fail with database errors after switching `DATABASE_URL`**
The test settings (`config.settings.test`) force SQLite in memory regardless of `DATABASE_URL`. Run tests with `--settings=config.settings.test`.

**`flake8` fails on line length**
Long data declarations are allowed up to 500 characters in `.flake8`. Real errors (F401, F821, F841, E741) must be fixed.
