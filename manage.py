#!/usr/bin/env python
"""Django management entry point for the Omnix project."""
import os
import sys
from pathlib import Path

from config.env import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")


def main() -> None:
    """Run administrative tasks."""
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.development")
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:  # pragma: no cover
        raise ImportError(
            "Django is not installed. Activate your virtualenv and run pip install -r requirements.txt"
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
