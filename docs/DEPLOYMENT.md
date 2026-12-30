# Deployment

## Topology

```
Internet -> Nginx (TLS) -> Daphne/ASGI (web) -> PostgreSQL (Neon or self-hosted)
                               |-> Redis (cache, Channels layer, Celery broker)
Celery worker (tasks)  +  Celery beat (scheduler)  -> Redis
Files: Cloudinary (CLOUDINARY_URL) or local media volume
```

The bundled `Dockerfile` runs the app with Daphne (HTTP + WebSockets). The same image runs the Celery worker and beat with a different command.

## Environment variables (production minimum)

| Variable | Example | Purpose |
| --- | --- | --- |
| `DJANGO_SETTINGS_MODULE` | `config.settings.production` | production settings |
| `DJANGO_SECRET_KEY` | 50+ random chars | sessions, JWT signing, fallback encryption |
| `FIELD_ENCRYPTION_KEY` | 44-char Fernet key | encrypts TOTP secrets, integration credentials, webhook secrets |
| `DJANGO_ALLOWED_HOSTS` | `erp.example.com` | host allow list |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://erp.example.com` | CSRF allow list |
| `SITE_URL` | `https://erp.example.com` | links in emails |
| `DATABASE_URL` | `postgresql://user:pass@host/db?sslmode=require` | PostgreSQL / Neon |
| `REDIS_URL` | `redis://redis:6379/1` | cache, Channels, sessions backend |
| `CELERY_BROKER_URL` | `redis://redis:6379/0` | broker |
| `CELERY_RESULT_BACKEND` | `redis://redis:6379/2` | task results |
| `CLOUDINARY_URL` | `cloudinary://key:secret@cloud` | signed-URL storage |
| SMTP variables | see `.env.example` | email verification/reset/notifications/reports |
| `AI_PROVIDER`, `AI_API_KEY`, `AI_BASE_URL`, `AI_MODEL` | optional | external LLM for the assistant |
| `SMS_PROVIDER`, `SMS_GATEWAY_URL`, `SMS_API_KEY`, `SMS_SENDER_ID` | optional | SMS delivery |
| `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID` | optional | WhatsApp Cloud API |

Production settings enable HTTPS redirect (disable with `DJANGO_SECURE_SSL_REDIRECT=False` only when TLS ends at a trusted proxy that sets `X-Forwarded-Proto`), HSTS (`DJANGO_SECURE_HSTS_SECONDS`), secure cookies, `X-Frame-Options: DENY`, `nosniff`, referrer policy and WhiteNoise compressed manifest static files.

## Docker Compose (single host)

```bash
cp .env.example .env
# edit .env: DJANGO_SECRET_KEY, FIELD_ENCRYPTION_KEY, DJANGO_ALLOWED_HOSTS,
#            DJANGO_CSRF_TRUSTED_ORIGINS, SITE_URL, CLOUDINARY_URL, SMTP, ...
docker compose up --build -d
docker compose ps
curl -fsS http://localhost/healthz
docker compose exec web python manage.py createsuperuser
```

- `web` starts with `entrypoint.sh`: `migrate --noinput`, `collectstatic --noinput --clear`, then Daphne.
- `worker` runs `celery -A config worker -l info --concurrency 2` (shares the image and migrations).
- `beat` runs `celery -A config beat` with `django_celery_beat.schedulers:DatabaseScheduler`.
- `nginx` proxies to `web:8000`, serves `/static/` from the shared volume and upgrades `/ws/` for Channels.
- Put TLS in front (cloud load balancer, Caddy/Traefik, or certbot inside the host). Set `DJANGO_SECURE_SSL_REDIRECT=True` when TLS terminates at the edge and forwards `X-Forwarded-Proto`.

## Managed hosting (Render, Railway, Fly.io, VPS without Docker)

- Build: `pip install -r requirements.txt && python manage.py collectstatic --noinput`
- Release: `python manage.py migrate --noinput`
- Start web: `daphne -b 0.0.0.0 -p $PORT config.asgi:application` (must be ASGI for WebSockets; if the platform supports only WSGI, use `gunicorn config.wsgi:application` and accept polling-only chat/notification fallbacks)
- Start worker: `celery -A config worker -l info`
- Start beat: `celery -A config beat -l info --scheduler django_celery_beat.schedulers:DatabaseScheduler`
- Set all environment variables above in the platform dashboard.

For **Neon**, use the pooled connection string with `?sslmode=require`; keep `DB_CONN_MAX_AGE=60`. The test suite also runs against PostgreSQL and Redis in CI (`.github/workflows/ci.yml`).

## Periodic tasks

Create `PeriodicTask` rows (Django admin → Periodic tasks) with these task paths:

| Task | Suggested interval |
| --- | --- |
| `apps.notifications.tasks.deliver_queued` | every 1–5 minutes |
| `apps.inventory.tasks.check_low_stock` | hourly |
| `apps.reports.tasks.run_due_schedules` | every 15–60 minutes |
| `apps.core.tasks.ping` | daily (connectivity check) |

## Backups and recovery

- Database: managed snapshots (Neon) or daily `pg_dump` + off-site copy.
- Media: Cloudinary keeps assets; if you use local media, back up the `media/` volume.
- Secrets: back up `DJANGO_SECRET_KEY` and `FIELD_ENCRYPTION_KEY` in a secret manager. Losing `FIELD_ENCRYPTION_KEY` means re-entering integration credentials, webhook secrets and 2FA enrollments.

## Security checklist

- [ ] Strong unique `DJANGO_SECRET_KEY` and `FIELD_ENCRYPTION_KEY`
- [ ] HTTPS everywhere, HSTS enabled, `DJANGO_SECURE_SSL_REDIRECT=True`
- [ ] `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS` limited to your domains
- [ ] Database and Redis not exposed publicly (private network / security groups)
- [ ] SMTP credentials in environment variables, not in git
- [ ] Django admin restricted (staff only; consider blocking `/admin/` at the proxy)
- [ ] Regular database and `.env` backups, tested restore
- [ ] Monitor `/healthz` and Celery worker/beat logs

## Smoke test after deploy

```bash
curl -fsS https://erp.example.com/healthz
curl -fsSI https://erp.example.com/accounts/login/ | head -1
curl -fsSI https://erp.example.com/api/schema/ | head -1
```

Then sign in, open the dashboard, `/api/docs/`, and send a test message in Chat (WebSocket path `/ws/chat/<room_id>/`).
