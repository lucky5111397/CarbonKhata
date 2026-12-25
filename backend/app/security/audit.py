"""Secret-safe audit event logging."""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session as ORMSession

from ..db.models import AuditEvent

_SENSITIVE_KEY_TOKENS: tuple[str, ...] = (
    "password",
    "passwd",
    "token",
    "secret",
    "api_key",
    "apikey",
    "authorization",
    "cookie",
    "csrf",
    "raw_text",
    "raw_extraction",
    "extracted_text",
    "credential",
    "private_key",
    "session_id",
    "session_token",
)

_SECRET_VALUE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-+/=]{12,}"),
    re.compile(r"\bAIza[0-9A-Za-z_\-]{20,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}\b"),
)

_MAX_STRING_LEN = 500
_MAX_COLLECTION_ITEMS = 50


def _is_sensitive_key(key: str) -> bool:
    lowered = key.strip().lower()
    return any(tok in lowered for tok in _SENSITIVE_KEY_TOKENS)


def sanitize_summary(text: str) -> str:
    cleaned = str(text or "").strip()
    for pattern in _SECRET_VALUE_PATTERNS:
        cleaned = pattern.sub("[REDACTED]", cleaned)
    if len(cleaned) > _MAX_STRING_LEN:
        return cleaned[: _MAX_STRING_LEN - 3] + "..."
    return cleaned


def _sanitize_value(value: Any, *, depth: int = 0) -> Any:
    if depth > 4:
        return "[TRUNCATED]"
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, str):
        return sanitize_summary(value)
    if isinstance(value, dict):
        return sanitize_metadata(value, _depth=depth + 1)
    if isinstance(value, (list, tuple, set)):
        items = list(value)[:_MAX_COLLECTION_ITEMS]
        return [_sanitize_value(item, depth=depth + 1) for item in items]
    return sanitize_summary(str(value))


def sanitize_metadata(
    metadata: dict[str, Any] | None,
    *,
    _depth: int = 0,
) -> dict[str, Any] | None:
    if metadata is None:
        return None
    if _depth > 4:
        return {"truncated": True}
    result: dict[str, Any] = {}
    for raw_key, raw_val in list(metadata.items())[:_MAX_COLLECTION_ITEMS]:
        key = str(raw_key)
        if _is_sensitive_key(key):
            continue
        result[key] = _sanitize_value(raw_val, depth=_depth)
    return result


def log_audit_event(
    db: ORMSession,
    *,
    action: str,
    entity_type: str,
    summary_safe: str,
    org_id: str | None = None,
    facility_id: str | None = None,
    actor_user_id: str | None = None,
    entity_id: str | None = None,
    metadata: dict[str, Any] | None = None,
    flush: bool = True,
) -> AuditEvent:
    """Persist an audit event after stripping sensitive keys and credential patterns."""
    event = AuditEvent(
        org_id=org_id,
        facility_id=facility_id,
        actor_user_id=actor_user_id,
        action=action.strip()[:120],
        entity_type=entity_type.strip()[:80],
        entity_id=str(entity_id)[:64] if entity_id is not None else None,
        summary_safe=sanitize_summary(summary_safe),
        metadata_safe_json=sanitize_metadata(metadata),
    )
    db.add(event)
    if flush:
        db.flush()
    return event
