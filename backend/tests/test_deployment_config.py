"""Production configuration and upgrade compatibility with disposable targets."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from io import StringIO
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from app.config import ConfigurationError, load_settings, reset_settings_cache


BACKEND_DIR = Path(__file__).resolve().parents[1]
PHASE1 = "0002_phase1_evidence_planning"
HEAD = "0003_phase2_targets_financing_passport"


@pytest.fixture
def production_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("app.config.load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DATABASE_MODE", "postgres")
    monkeypatch.setenv("DATABASE_URL", "postgresql://127.0.0.1:18769/carbonkhata_offline")
    monkeypatch.setenv("SESSION_SECRET", "synthetic-test-setting")
    monkeypatch.setenv("COOKIE_SECURE", "true")
    monkeypatch.setenv("APP_BASE_URL", "https://app.example.test/")
    monkeypatch.setenv("CORS_ORIGINS", "https://app.example.test")
    monkeypatch.setenv("PRIVATE_STORAGE_DIR", str(tmp_path / "private_uploads"))
    monkeypatch.setenv("AMD_TOKENLAB_API_KEY", " ")
    monkeypatch.setenv("GEMINI_API_KEY", " ")
    reset_settings_cache()
    yield
    reset_settings_cache()


def test_production_uses_public_frontend_for_passport_links(production_environment):
    settings = load_settings()

    assert settings.app_base_url == "https://app.example.test"
    assert settings.cors_origins == (settings.app_base_url,)
    assert settings.is_postgres and settings.cookie_secure


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("APP_BASE_URL", ""),
        ("APP_BASE_URL", "https://127.0.0.1"),
        ("APP_BASE_URL", "https://app.example.test/other"),
        ("CORS_ORIGINS", "*"),
        ("CORS_ORIGINS", "https://other.example.test"),
        ("PRIVATE_STORAGE_DIR", "uploads"),
        ("DATABASE_MODE", "sqlite_dev"),
    ],
)
def test_production_rejects_unsafe_config(
    production_environment, monkeypatch: pytest.MonkeyPatch, name: str, value: str
):
    monkeypatch.setenv(name, value)

    with pytest.raises(ConfigurationError, match=name):
        load_settings()


@pytest.mark.parametrize("upgrade_range", ["head", f"{PHASE1}:head"])
def test_postgresql_sql_can_store_the_existing_phase2_revision_id(
    production_environment, upgrade_range: str
):
    output = StringIO()
    config = Config(str(BACKEND_DIR / "alembic.ini"), output_buffer=output)
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))

    command.upgrade(config, upgrade_range, sql=True)
    sql = output.getvalue()

    widening = sql.index("ALTER TABLE alembic_version ALTER COLUMN version_num TYPE VARCHAR(64)")
    stamp = sql.index(f"UPDATE alembic_version SET version_num='{HEAD}'")
    assert widening < stamp


def test_sqlite_phase1_upgrade_preserves_implementation_items(
    production_environment, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    database_file = tmp_path / "phase1.sqlite3"
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_MODE", "sqlite_dev")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{database_file.as_posix()}")
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    command.upgrade(config, PHASE1)

    with closing(sqlite3.connect(database_file)) as db, db:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute(
            """INSERT INTO organisations
               (id, name, currency, is_demo_sandbox, onboarding_completed, version, created_at, updated_at)
               VALUES ('org', 'Synthetic supplier', 'INR', 0, 1, 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"""
        )
        db.execute(
            """INSERT INTO facilities (id, org_id, name, active, version, created_at, updated_at)
               VALUES ('plant', 'org', 'Synthetic plant', 1, 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"""
        )
        db.execute(
            """INSERT INTO implementation_items
               (id, org_id, facility_id, title, status, version, created_at, updated_at)
               VALUES ('item', 'org', 'plant', 'Repair leaks', 'completed', 2, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"""
        )

    command.upgrade(config, "head")
    command.upgrade(config, "head")

    with closing(sqlite3.connect(database_file)) as db, db:
        assert db.execute("SELECT version_num FROM alembic_version").fetchone() == (HEAD,)
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        item = db.execute("SELECT org_id, facility_id, status, version, target_id FROM implementation_items")
        assert item.fetchall() == [("org", "plant", "completed", 2, None)]
        db.execute("UPDATE implementation_items SET status = 'monitoring' WHERE id = 'item'")
