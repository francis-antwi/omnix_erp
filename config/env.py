"""Minimal .env loader shared by manage.py, wsgi, asgi and celery (no extra dependency)."""

import os
from pathlib import Path


def load_dotenv(path: Path | str) -> None:
    """Load KEY=VALUE pairs from a .env file without overriding existing env vars."""
    path = Path(path)
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value
