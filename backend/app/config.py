"""Typed runtime configuration for CarbonKhata backend.

Explicit database mode selection prevents silent SQLite fallbacks in production
or when PostgreSQL is configured. No legacy Ollama or GOOGLE_API_KEY aliases are read.
"""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = BACKEND_DIR / ".data"
DEFAULT_STORAGE_DIR = DEFAULT_DATA_DIR / "private_uploads"
DEFAULT_SQLITE_PATH = DEFAULT_DATA_DIR / "carbonkhata.db"
DEFAULT_SESSION_SECRET_PATH = DEFAULT_DATA_DIR / ".session_secret"
ENV_FILE_PATH = BACKEND_DIR / ".env"

DEFAULT_CORS_ORIGINS: tuple[str, ...] = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
)

VALID_DATABASE_MODES: frozenset[str] = frozenset({"sqlite_dev", "postgres"})
VALID_APP_ENVS: frozenset[str] = frozenset({"development", "test", "staging", "production"})


class ConfigurationError(RuntimeError):
    """Raised when backend configuration is missing, invalid, or unsafe."""


def _parse_bool(raw: str | None, default: bool = False) -> bool:
    if raw is None or not raw.strip():
        return default
    lowered = raw.strip().lower()
    if lowered in {"1", "true", "yes", "on"}:
        return True
    if lowered in {"0", "false", "no", "off"}:
        return False
    raise ConfigurationError(f"Invalid boolean setting value: {raw!r}")


def _parse_int(raw: str | None, default: int, *, minimum: int = 1, name: str = "value") -> int:
    if raw is None or not raw.strip():
        return default
    try:
        parsed = int(raw.strip())
    except ValueError as exc:
        raise ConfigurationError(f"Invalid integer for {name}: {raw!r}") from exc
    if parsed < minimum:
        raise ConfigurationError(f"{name} must be >= {minimum}, got {parsed}")
    return parsed


def _parse_cors_origins(raw: str | None) -> tuple[str, ...]:
    if not raw or not raw.strip():
        return DEFAULT_CORS_ORIGINS
    origins = tuple(origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip())
    return origins or DEFAULT_CORS_ORIGINS


def _normalize_base_url(raw: str | None, default: str) -> str:
    value = (raw or "").strip() or default
    return value.rstrip("/")


def _require_https_origin(value: str, name: str) -> None:
    error = f"{name} requires a public HTTPS origin in production."
    try:
        url = urlsplit(value)
        hostname = (url.hostname or "").rstrip(".")
        port = url.port
    except ValueError:
        raise ConfigurationError(error) from None
    if (
        not hostname
        or url.scheme != "https"
        or "." not in hostname
        or hostname.endswith(".localhost")
        or hostname.startswith("127.")
        or hostname == "0.0.0.0"
        or port == 0
        or url.username is not None
        or url.path
        or "?" in value
        or "#" in value
        or any(character.isspace() for character in value)
    ):
        raise ConfigurationError(error)


def _resolve_database_url(app_env: str, database_mode: str, raw_url: str) -> str:
    cleaned_url = raw_url.strip()
    if cleaned_url:
        lowered = cleaned_url.lower()
        if database_mode == "postgres":
            if lowered.startswith("postgres://"):
                return "postgresql+psycopg://" + cleaned_url[len("postgres://") :]
            if lowered.startswith("postgresql://"):
                return "postgresql+psycopg://" + cleaned_url[len("postgresql://") :]
            if lowered.startswith("postgresql+"):
                return cleaned_url
            raise ConfigurationError(
                "DATABASE_MODE=postgres requires a PostgreSQL DATABASE_URL."
            )
        if database_mode == "sqlite_dev":
            if not lowered.startswith("sqlite"):
                raise ConfigurationError(
                    "DATABASE_MODE=sqlite_dev cannot be combined with a non-SQLite DATABASE_URL."
                )
            return cleaned_url

    if app_env == "development" and database_mode == "sqlite_dev":
        return f"sqlite:///{DEFAULT_SQLITE_PATH.resolve().as_posix()}"

    raise ConfigurationError(
        "DATABASE_URL must be explicitly set unless APP_ENV=development and DATABASE_MODE=sqlite_dev."
    )


def _read_existing_secret_file(path: Path) -> str:
    try:
        if path.is_file():
            return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    return ""


def _persist_dev_secret_file(path: Path, secret_value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(secret_value, encoding="utf-8")
    try:
        os.chmod(tmp_path, 0o600)
    except OSError:
        pass
    os.replace(tmp_path, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


@dataclass(frozen=True)
class Settings:
    app_env: str
    host: str
    port: int
    cors_origins: tuple[str, ...]
    database_mode: str
    database_url: str = field(repr=False)
    data_dir: Path
    private_storage_dir: Path
    session_secret_file: Path
    session_secret: str = field(repr=False)
    cookie_secure: bool
    session_ttl_hours: int
    amd_tokenlab_api_key: str = field(repr=False)
    amd_tokenlab_base_url: str
    amd_tokenlab_model: str
    gemini_api_key: str = field(repr=False)
    gemini_model: str
    tally_connector_url: str
    app_base_url: str = "http://127.0.0.1:5173"

    @property
    def allow_all_cors_origins(self) -> bool:
        return "*" in self.cors_origins

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.lower().startswith("sqlite")

    @property
    def is_postgres(self) -> bool:
        return self.database_url.lower().startswith("postgresql")

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def is_amd_configured(self) -> bool:
        return bool(self.amd_tokenlab_api_key.strip())

    @property
    def is_gemini_configured(self) -> bool:
        return bool(self.gemini_api_key.strip())

    def ensure_directories(self) -> dict[str, Path]:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.private_storage_dir.mkdir(parents=True, exist_ok=True)
        return {
            "data_dir": self.data_dir,
            "private_storage_dir": self.private_storage_dir,
        }

    def get_session_secret(self) -> str:
        """Return configured secret, or persist/load a stable CSPRNG secret in non-prod."""
        if self.session_secret:
            return self.session_secret
        if self.is_production:
            raise ConfigurationError("SESSION_SECRET must be set in production.")
        existing = _read_existing_secret_file(self.session_secret_file)
        if existing:
            return existing
        generated = secrets.token_urlsafe(48)
        _persist_dev_secret_file(self.session_secret_file, generated)
        return generated


def load_settings() -> Settings:
    load_dotenv(ENV_FILE_PATH, override=False)

    app_env = (os.getenv("APP_ENV") or "development").strip().lower()
    if app_env not in VALID_APP_ENVS:
        raise ConfigurationError(
            f"APP_ENV must be one of {sorted(VALID_APP_ENVS)}, got {app_env!r}"
        )

    database_mode = (os.getenv("DATABASE_MODE") or "sqlite_dev").strip().lower()
    if database_mode not in VALID_DATABASE_MODES:
        raise ConfigurationError(
            f"DATABASE_MODE must be one of {sorted(VALID_DATABASE_MODES)}, got {database_mode!r}"
        )
    if app_env == "production" and database_mode != "postgres":
        raise ConfigurationError("DATABASE_MODE must be postgres in production.")

    raw_database_url = os.getenv("DATABASE_URL") or ""
    database_url = _resolve_database_url(app_env, database_mode, raw_database_url)

    raw_storage_dir = (os.getenv("PRIVATE_STORAGE_DIR") or "").strip()
    if app_env == "production" and not Path(raw_storage_dir).is_absolute():
        raise ConfigurationError("PRIVATE_STORAGE_DIR must point to an absolute persistent storage path in production.")
    private_storage_dir = Path(raw_storage_dir).expanduser() if raw_storage_dir else DEFAULT_STORAGE_DIR
    if not private_storage_dir.is_absolute():
        private_storage_dir = (BACKEND_DIR / private_storage_dir).resolve()

    raw_session_secret = (os.getenv("SESSION_SECRET") or "").strip()
    if app_env == "production" and not raw_session_secret:
        raise ConfigurationError("SESSION_SECRET must be explicitly set when APP_ENV=production.")
    session_secret = raw_session_secret or _read_existing_secret_file(DEFAULT_SESSION_SECRET_PATH)

    cookie_secure_default = app_env == "production"
    cookie_secure = _parse_bool(os.getenv("COOKIE_SECURE"), default=cookie_secure_default)
    if app_env == "production" and not cookie_secure:
        raise ConfigurationError("COOKIE_SECURE must be true when APP_ENV=production.")

    session_ttl_hours = _parse_int(
        os.getenv("SESSION_TTL_HOURS"),
        default=24,
        minimum=1,
        name="SESSION_TTL_HOURS",
    )

    host = (os.getenv("HOST") or "127.0.0.1").strip()
    port = _parse_int(os.getenv("PORT"), default=8000, minimum=1, name="PORT")
    cors_origins = _parse_cors_origins(os.getenv("CORS_ORIGINS"))

    # Read ONLY explicit provider keys. Do NOT read GOOGLE_API_KEY or Ollama settings.
    amd_api_key = (os.getenv("AMD_TOKENLAB_API_KEY") or "").strip()
    amd_base_url = _normalize_base_url(
        os.getenv("AMD_TOKENLAB_BASE_URL"),
        "https://api.tokenlab.amd.com/v1",
    )
    amd_model = (os.getenv("AMD_TOKENLAB_MODEL") or "Qwen3.8-27B").strip()

    gemini_api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    gemini_model = (os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite").strip()

    tally_connector_url = (os.getenv("TALLY_CONNECTOR_URL") or "").strip()
    app_base_url = _normalize_base_url(
        os.getenv("APP_BASE_URL"),
        "http://127.0.0.1:5173",
    )
    if app_env == "production":
        _require_https_origin(app_base_url, "APP_BASE_URL")
        for origin in cors_origins:
            _require_https_origin(origin, "CORS_ORIGINS")
        if app_base_url not in cors_origins:
            raise ConfigurationError("CORS_ORIGINS must include APP_BASE_URL in production.")

    return Settings(
        app_env=app_env,
        host=host,
        port=port,
        cors_origins=cors_origins,
        database_mode=database_mode,
        database_url=database_url,
        data_dir=DEFAULT_DATA_DIR,
        private_storage_dir=private_storage_dir,
        session_secret_file=DEFAULT_SESSION_SECRET_PATH,
        session_secret=session_secret,
        cookie_secure=cookie_secure,
        session_ttl_hours=session_ttl_hours,
        amd_tokenlab_api_key=amd_api_key,
        amd_tokenlab_base_url=amd_base_url,
        amd_tokenlab_model=amd_model,
        gemini_api_key=gemini_api_key,
        gemini_model=gemini_model,
        tally_connector_url=tally_connector_url,
        app_base_url=app_base_url,
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return load_settings()


def reset_settings_cache() -> None:
    get_settings.cache_clear()


def ensure_data_dirs() -> dict[str, Path]:
    return get_settings().ensure_directories()
