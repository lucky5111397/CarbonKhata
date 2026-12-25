"""Manual database initialization CLI (runs Alembic migrations to head).

Usage (run explicitly from backend/):
    venv\\Scripts\\python.exe scripts\\init_db.py

Never runs automatically on FastAPI startup. Does NOT silently fall back to SQLite
if DATABASE_URL or PostgreSQL fails.
"""

from __future__ import annotations

import sys
from pathlib import Path

from alembic import command
from alembic.config import Config

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings  # noqa: E402


def main() -> int:
    settings = get_settings()
    if settings.is_sqlite and settings.app_env == "development":
        settings.ensure_directories()

    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    # Escape '%' so configparser interpolation does not fail on URL-encoded credentials/paths.
    alembic_cfg.set_main_option("sqlalchemy.url", settings.database_url.replace("%", "%%"))

    print(
        f"Running Alembic upgrade head (env={settings.app_env}, mode={settings.database_mode})..."
    )
    command.upgrade(alembic_cfg, "head")
    print("Database schema is up to date.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
