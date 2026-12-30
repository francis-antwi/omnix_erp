#!/usr/bin/env bash
# Container entrypoint: wait for the database, apply migrations, collect static files, then run the command.
set -euo pipefail

echo "[entrypoint] Applying database migrations..."
python manage.py migrate --noinput

echo "[entrypoint] Collecting static files..."
python manage.py collectstatic --noinput --clear >/dev/null

if [ "${RUN_COLLECT_STATIC_ONLY:-0}" = "1" ]; then
  exit 0
fi

exec "$@"
