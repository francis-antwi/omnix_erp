# Upgrade guide

## Before you upgrade

1. **Back up the database** (`pg_dump` for PostgreSQL, copy `db.sqlite3` for local use) and the media folder if you do not use Cloudinary.
2. Keep `FIELD_ENCRYPTION_KEY` unchanged. If it changes, stored TOTP secrets, integration credentials and webhook secrets become unreadable.
3. Read the changelog/commit list for new environment variables and compare with `.env.example`.
4. Schedule a short maintenance window for production.

## Standard upgrade steps (virtual machine / bare metal)

```bash
git pull                          # or unpack the new release
source .venv/bin/activate
pip install -r requirements.txt   # pinned versions from the new release
python manage.py check --deploy   # optional but recommended
python manage.py migrate          # apply new migrations (safe to re-run)
python manage.py collectstatic --noinput --clear
python manage.py shell -c "from apps.accounts.models import Role; Role.ensure_defaults()"   # refresh built-in roles
# restart the ASGI server, Celery worker and Celery beat
sudo systemctl restart omnix  # or supervisor/docker compose restart
curl -fsS https://your-domain/healthz
```

## Docker / Docker Compose

```bash
git pull
docker compose build
docker compose run --rm web python manage.py migrate
docker compose up -d
docker compose logs -f web worker beat
```

The container entrypoint already runs `migrate --noinput` and `collectstatic --noinput --clear` on start; the explicit `run --rm web python manage.py migrate` step lets you see migration output before traffic switches.

## After the upgrade

- Check `/healthz` returns `{"status": "ok"}`.
- Sign in and verify the dashboard loads.
- Check `/api/schema/` renders and `/api/docs/` opens (API contract).
- Review the audit log (`/audit/activity/`) and Celery beat logs for failed scheduled tasks.
- If a release adds a periodic task, add a `PeriodicTask` row in the Django admin (Celery beat database scheduler) or your cron file.

## Zero-downtime notes

- Run migrations before starting new code only when migrations are backwards compatible (additive). Destructive migrations (removed fields/tables) need the normal stop → migrate → start order.
- `collectstatic --clear` is fast with WhiteNoise; for Nginx serving `/static/`, the shared `staticfiles` volume is remounted on restart.
- WebSocket clients reconnect automatically after the server restarts (the browser chat page reconnects when you reopen the room).

## Rolling back

1. Stop the app (`docker compose down` or stop the service).
2. Restore the previous code version.
3. Restore the database backup if the new version already ran migrations. Django migrations that add tables can usually stay, but reverting is safest with a restore.
4. Restore `.env` if you changed variables.
5. Start the old version and check `/healthz`.
