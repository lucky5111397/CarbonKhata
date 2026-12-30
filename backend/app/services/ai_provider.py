"""Shared Google Gemini AI service for CarbonKhata chat and document extraction.

Google Gemini REST API (generateContent with x-goog-api-key header) is the
only supported cloud AI provider. The application remains fully functional in
deterministic local/manual mode when no Gemini key is configured.

Security and reliability invariants:
- No credentials are hardcoded, logged, or forwarded across redirects.
- get_provider_status() performs ZERO network or model calls.
- diagnose_providers() is manual-only and never runs on startup or status polls.
- Cloud calls redact PII/tax/banking/credential patterns before transmission.
- Policy refusals are respected without retry.
- Partial or malformed outputs are rejected and never fabricated.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
import threading
import time
from contextlib import nullcontext
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Literal, Optional, Sequence, Tuple, Type, TypeVar
from urllib.parse import quote

import httpx
from pydantic import BaseModel, ValidationError

from ..config import get_settings

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

ProviderName = Literal["gemini"]
ProviderHealthState = Literal[
    "connected_last_request",
    "configured",
    "temporarily_unavailable",
    "manual_mode",
]
ConsentMode = Literal["local_only", "gemini_only"]

DEFAULT_CONNECT_TIMEOUT_S = 10.0
DEFAULT_READ_TIMEOUT_S = 12.0
CHAT_PROVIDER_DEADLINE_S = 12.0
DOCUMENT_READ_TIMEOUT_S = 20.0
DEFAULT_WRITE_TIMEOUT_S = 10.0
DEFAULT_POOL_TIMEOUT_S = 10.0

TRANSIENT_COOLDOWN_S = 60
AUTH_COOLDOWN_S = 300
MAX_TRANSIENT_RETRIES = 1

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
_SAFE_MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\-]{0,127}$")
_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", flags=re.DOTALL | re.IGNORECASE)
_THINK_OPEN_RE = re.compile(r"<think>.*", flags=re.DOTALL | re.IGNORECASE)
_FENCED_JSON_RE = re.compile(r"```(?:json)?\s*(.*?)```", flags=re.DOTALL | re.IGNORECASE)

_GEMINI_REFUSAL_REASONS = frozenset(
    {
        "SAFETY",
        "RECITATION",
        "BLOCKLIST",
        "PROHIBITED_CONTENT",
        "SPII",
        "IMAGE_SAFETY",
    }
)


# ---------------------------------------------------------------------------
# Public data structures
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ImageInput:
    """Bounded raster image payload for Gemini vision calls."""

    mime_type: str
    data_bytes: bytes

    def to_base64(self) -> str:
        return base64.b64encode(self.data_bytes).decode("ascii")

    def to_data_uri(self) -> str:
        return f"data:{self.mime_type};base64,{self.to_base64()}"


class AIProviderResponse(BaseModel):
    """Normalized outcome from a single Gemini request."""

    ok: bool
    text: Optional[str] = None
    parsed: Optional[Any] = None
    provider_used: str = "none"
    model_used: Optional[str] = None
    used_vision: bool = False
    refused: bool = False
    error_code: Optional[str] = None
    provider_status: ProviderHealthState = "manual_mode"
    latency_ms: Optional[int] = None
    http_status: Optional[int] = None
    redaction_applied: bool = True


@dataclass
class _ProviderCircuitState:
    last_success_at: Optional[datetime] = None
    last_failure_at: Optional[datetime] = None
    cooldown_until: Optional[datetime] = None
    last_error_code: Optional[str] = None
    vision_capability: Literal["assumed_supported", "verified", "unsupported"] = (
        "assumed_supported"
    )
    last_latency_ms: Optional[int] = None


@dataclass
class _RuntimeRegistry:
    lock: threading.Lock = field(default_factory=threading.Lock)
    providers: Dict[str, _ProviderCircuitState] = field(
        default_factory=lambda: {"gemini": _ProviderCircuitState()}
    )
    last_provider_used: Optional[str] = None
    last_success_at: Optional[datetime] = None
    last_error_code: Optional[str] = None


_STATE = _RuntimeRegistry()


def reset_provider_state() -> None:
    """Reset in-memory circuit breakers and status snapshots (no network calls)."""
    with _STATE.lock:
        _STATE.providers = {"gemini": _ProviderCircuitState()}
        _STATE.last_provider_used = None
        _STATE.last_success_at = None
        _STATE.last_error_code = None


# ---------------------------------------------------------------------------
# Consent and redaction helpers
# ---------------------------------------------------------------------------


def consent_allows_cloud(consent_mode: Optional[str]) -> bool:
    """Return True only when explicit Gemini cloud consent is present."""
    normalized = (consent_mode or "local_only").strip().lower()
    return normalized == "gemini_only"


# Pre-compiled redaction patterns applied prior to any cloud transmission.
_REDACTION_PATTERNS: Tuple[Tuple[re.Pattern[str], str], ...] = (
    # Credential / key headers and tokens
    (re.compile(r"(?i)\b(bearer)\s+[A-Za-z0-9._\-+/=]{12,}"), r"\1 [REDACTED_TOKEN]"),
    (
        re.compile(
            r"(?i)\b(x-goog-api-key|authorization|api[_-]?key|access[_-]?token|secret)\s*[:=]\s*['\"]?[^\s'\",;]{8,}['\"]?"
        ),
        r"\1: [REDACTED_SECRET]",
    ),
    (re.compile(r"\bAIza[0-9A-Za-z\-_]{20,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bsk-[0-9A-Za-z\-_]{16,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bgh[pousr]_[0-9A-Za-z]{20,}\b"), "[REDACTED_API_KEY]"),
    # Email addresses
    (
        re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"),
        "[REDACTED_EMAIL]",
    ),
    # Indian GSTIN (15 chars) and PAN (10 chars)
    (
        re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b"),
        "[REDACTED_GSTIN]",
    ),
    (re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"), "[REDACTED_PAN]"),
    # IFSC code
    (re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b"), "[REDACTED_IFSC]"),
    # Aadhaar-like spaced 12 digits
    (re.compile(r"\b\d{4}\s\d{4}\s\d{4}\b"), "[REDACTED_ID]"),
    # Labeled bank account numbers (preserve unlabeled quantities)
    (
        re.compile(
            r"(?i)\b((?:bank\s*)?(?:account|acct|a/c)\s*(?:no|number|#)?\s*[:\-]?\s*)[0-9Xx\- ]{8,24}"
        ),
        r"\1[REDACTED_ACCOUNT]",
    ),
    # UPI handles (skip common domain-less tokens without dot)
    (
        re.compile(
            r"(?i)\b(upi(?:\s*id)?\s*[:\-]?\s*)[A-Za-z0-9._\-]{2,}@[A-Za-z0-9]{2,}"
        ),
        r"\1[REDACTED_UPI]",
    ),
    # Indian mobile numbers (+91 / 91 prefix or bare 10-digit starting 6-9)
    (
        re.compile(r"(?<!\d)(?:\+91[\s\-]?|91[\s\-])[6-9]\d{4}[\s\-]?\d{5}(?!\d)"),
        "[REDACTED_PHONE]",
    ),
    (
        re.compile(r"(?i)\b((?:tel|phone|ph|mob|mobile|contact)\s*(?:no\.?)?\s*[:\-]?\s*)[+\d][\d\s\-()]{7,16}"),
        r"\1[REDACTED_PHONE]",
    ),
    (
        re.compile(r"(?<![\d.,/])[6-9]\d{9}(?![\d.,/])"),
        "[REDACTED_PHONE]",
    ),
)


def redact_sensitive_text(text: str) -> str:
    """Redact emails, phones, PAN/GSTIN, bank/IFSC/account numbers, and API keys."""
    if not text:
        return ""
    redacted = text
    for pattern, replacement in _REDACTION_PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted


# ---------------------------------------------------------------------------
# Gemini URL and settings normalization
# ---------------------------------------------------------------------------


def _build_gemini_generate_url(model: str) -> Optional[str]:
    model_id = (model or "").strip().removeprefix("models/")
    if not _SAFE_MODEL_RE.fullmatch(model_id):
        return None
    return f"{GEMINI_API_BASE}/{quote(model_id, safe='.-_')}:generateContent"


def _get_provider_config(provider: ProviderName = "gemini") -> Dict[str, Any]:
    if provider != "gemini":
        return {
            "api_key": "",
            "endpoint": None,
            "model": None,
            "configured": False,
            "config_error": "not_configured",
            "key_format_mismatch": None,
        }
    settings = get_settings()
    api_key = (settings.gemini_api_key or "").strip()
    model = (settings.gemini_model or "").strip().removeprefix("models/")
    endpoint = _build_gemini_generate_url(model)

    model_ok = bool(_SAFE_MODEL_RE.fullmatch(model)) and model != api_key
    # Do not reject unusual credential formats solely on shape; only enforce
    # that the key is safe to place in an HTTP header. Google validates the key.
    unsafe_header = bool(api_key and not re.fullmatch(r"[!-~]+", api_key))
    error = None
    if api_key:
        if unsafe_header:
            error = "invalid_key_format"
        elif not model_ok:
            error = "invalid_model"
        elif not endpoint:
            error = "invalid_config"
    return {
        "api_key": api_key,
        "endpoint": endpoint,
        "model": model if model_ok else None,
        "configured": bool(api_key and not error),
        "config_error": error,
        "key_format_mismatch": False if api_key else None,
    }


# ---------------------------------------------------------------------------
# Circuit breaker and status tracking (zero network calls)
# ---------------------------------------------------------------------------


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso_utc(dt: Optional[datetime]) -> Optional[str]:
    return dt.isoformat() if dt else None


def _is_in_cooldown(state: _ProviderCircuitState, now: datetime) -> bool:
    return state.cooldown_until is not None and now < state.cooldown_until


def _record_success(
    provider: ProviderName,
    *,
    latency_ms: int,
    used_vision: bool = False,
) -> None:
    now = _utc_now()
    with _STATE.lock:
        st = _STATE.providers[provider]
        st.last_success_at = now
        st.cooldown_until = None
        st.last_error_code = None
        st.last_latency_ms = latency_ms
        if used_vision:
            st.vision_capability = "verified"
        _STATE.last_provider_used = provider
        _STATE.last_success_at = now
        _STATE.last_error_code = None


def _record_failure(
    provider: ProviderName,
    error_code: str,
    *,
    cooldown_seconds: int = 0,
    mark_vision_unsupported: bool = False,
    latency_ms: Optional[int] = None,
) -> None:
    now = _utc_now()
    with _STATE.lock:
        st = _STATE.providers[provider]
        st.last_failure_at = now
        st.last_error_code = error_code
        st.last_latency_ms = latency_ms
        if cooldown_seconds > 0:
            st.cooldown_until = now + timedelta(seconds=cooldown_seconds)
        if mark_vision_unsupported:
            st.vision_capability = "unsupported"
        _STATE.last_error_code = error_code


def _derive_provider_health(
    configured: bool, st: _ProviderCircuitState, now: datetime
) -> ProviderHealthState:
    if not configured:
        return "manual_mode"
    if _is_in_cooldown(st, now):
        return "temporarily_unavailable"
    if st.last_success_at is not None and (
        st.last_failure_at is None or st.last_success_at >= st.last_failure_at
    ):
        return "connected_last_request"
    return "configured"


def get_provider_status() -> Dict[str, Any]:
    """Return honest Gemini configuration and last-request state with ZERO model calls."""
    now = _utc_now()
    cfg = _get_provider_config("gemini")

    with _STATE.lock:
        st = _ProviderCircuitState(**_STATE.providers["gemini"].__dict__)
        last_provider_used = _STATE.last_provider_used
        last_success_at = _STATE.last_success_at
        last_error_code = _STATE.last_error_code

    health = _derive_provider_health(cfg["configured"], st, now)
    detail = {
        "provider": "gemini",
        "configured": cfg["configured"],
        "model": cfg["model"],
        "status": health,
        "supports_vision": st.vision_capability != "unsupported",
        "vision_capability": st.vision_capability,
        "last_success_at": _iso_utc(st.last_success_at),
        "last_failure_at": _iso_utc(st.last_failure_at),
        "cooldown_until": _iso_utc(st.cooldown_until)
        if _is_in_cooldown(st, now)
        else None,
        "last_error_code": st.last_error_code or cfg["config_error"],
        "last_latency_ms": st.last_latency_ms,
    }

    return {
        "status": health,
        "provider": "gemini",
        "primary_provider": "gemini",
        "last_provider_used": last_provider_used,
        "last_success_at": _iso_utc(last_success_at),
        "last_error_code": last_error_code,
        "providers": {"gemini": detail},
        "mode_note": "Status shows your Gemini setup and the outcome of the most recent request.",
    }


def _current_overall_status() -> ProviderHealthState:
    return get_provider_status()["status"]


# ---------------------------------------------------------------------------
# Response parsing helpers
# ---------------------------------------------------------------------------


def _strip_reasoning(text: str) -> str:
    cleaned = _THINK_BLOCK_RE.sub("", text or "")
    cleaned = _THINK_OPEN_RE.sub("", cleaned)
    return cleaned.strip()


def _extract_json_object(text: str) -> Optional[Any]:
    cleaned = _strip_reasoning(text)
    if not cleaned:
        return None
    fenced = _FENCED_JSON_RE.search(cleaned)
    if fenced:
        cleaned = fenced.group(1).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(cleaned[start : end + 1])
        except json.JSONDecodeError:
            return None
    return None


def _timeout(*, bounded: bool) -> httpx.Timeout:
    return httpx.Timeout(
        connect=DEFAULT_CONNECT_TIMEOUT_S,
        read=DEFAULT_READ_TIMEOUT_S if bounded else DOCUMENT_READ_TIMEOUT_S,
        write=DEFAULT_WRITE_TIMEOUT_S,
        pool=DEFAULT_POOL_TIMEOUT_S,
    )


def _post_with_deadline(
    endpoint: str, headers: Dict[str, str], payload: Dict[str, Any]
) -> httpx.Response:
    async def post() -> httpx.Response:
        async with httpx.AsyncClient(
            timeout=_timeout(bounded=True), follow_redirects=False, trust_env=False
        ) as client:
            return await asyncio.wait_for(
                client.post(endpoint, headers=headers, json=payload),
                timeout=CHAT_PROVIDER_DEADLINE_S,
            )

    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(post())
    finally:
        # A timed-out DNS lookup can still be finishing in the executor.
        # Closing without waiting keeps that work off the chat response path.
        loop.close()


def _classify_http_status(response: httpx.Response) -> Tuple[str, int, bool]:
    """Translate Gemini replies to safe error codes."""
    status_code = response.status_code
    if status_code in (400, 403, 404, 422):
        try:
            data = response.json()
        except ValueError:
            data = None
        error = data.get("error") if isinstance(data, dict) else None
        if isinstance(error, dict):
            codes = {str(error.get(field, "")).lower() for field in ("code", "status")}
            details = error.get("details")
            if isinstance(details, list):
                codes.update(str(d.get("reason", "")).lower() for d in details if isinstance(d, dict))
            if codes & {"api_key_invalid", "api_key_expired", "invalid_api_key", "invalid_token"}:
                return "auth_error", AUTH_COOLDOWN_S, False
            if codes & {"model_not_found", "unknown_model", "invalid_model", "not_found"}:
                return "model_not_found", AUTH_COOLDOWN_S, False
    if status_code == 401:
        return "auth_error", AUTH_COOLDOWN_S, False
    if status_code == 403:
        return "forbidden", AUTH_COOLDOWN_S, False
    if status_code == 404:
        return "model_not_found", AUTH_COOLDOWN_S, False
    if status_code in (408, 504):
        return "timeout", TRANSIENT_COOLDOWN_S, True
    if status_code == 429:
        return "rate_limited", TRANSIENT_COOLDOWN_S, False
    if 500 <= status_code <= 599:
        return "server_error", TRANSIENT_COOLDOWN_S, True
    return "invalid_request", 0, False


def _looks_like_vision_unsupported(response_text_lower: str) -> bool:
    markers = (
        "image_url",
        "does not support image",
        "images are not supported",
        "multimodal",
        "vision is not supported",
        "unsupported content type",
        "inline_data",
    )
    return any(m in response_text_lower for m in markers)


# ---------------------------------------------------------------------------
# Gemini HTTP adapter (strictly isolated headers, no redirects, no proxy env)
# ---------------------------------------------------------------------------


def _call_gemini(
    *,
    system_prompt: str,
    contents: List[Dict[str, Any]],
    temperature: float,
    max_tokens: int,
    json_mode: bool,
    has_images: bool,
    bounded: bool = False,
    probe: bool = False,
) -> AIProviderResponse:
    provider: ProviderName = "gemini"
    cfg = _get_provider_config(provider)
    if not cfg["configured"]:
        err = cfg["config_error"] or "not_configured"
        return AIProviderResponse(
            ok=False,
            provider_used=provider,
            model_used=cfg["model"],
            error_code=err,
            provider_status=_current_overall_status(),
        )

    skip_reason = None
    with _STATE.lock:
        st = _STATE.providers[provider]
        if not probe and _is_in_cooldown(st, _utc_now()):
            skip_reason = st.last_error_code or "cooldown_active"
        elif has_images and st.vision_capability == "unsupported":
            skip_reason = "vision_unsupported"
    if skip_reason:
        return AIProviderResponse(
            ok=False,
            provider_used=provider,
            model_used=cfg["model"],
            error_code=skip_reason,
            provider_status=_current_overall_status(),
        )

    gen_config: Dict[str, Any] = {
        "temperature": temperature,
        "maxOutputTokens": max_tokens,
    }
    if json_mode:
        gen_config["responseMimeType"] = "application/json"

    payload: Dict[str, Any] = {
        "contents": contents,
        "generationConfig": gen_config,
    }
    if system_prompt:
        payload["system_instruction"] = {"parts": [{"text": system_prompt}]}

    # Pass Gemini key ONLY in x-goog-api-key header (never in URL query string).
    headers = {
        "x-goog-api-key": cfg["api_key"],
        "Content-Type": "application/json",
    }

    started = time.monotonic()
    last_error = "network_error"
    last_cooldown = TRANSIENT_COOLDOWN_S

    retries = 0 if bounded else MAX_TRANSIENT_RETRIES
    client_context = nullcontext() if bounded else httpx.Client(
        timeout=_timeout(bounded=False), follow_redirects=False, trust_env=False
    )
    with client_context as client:
        for attempt in range(retries + 1):
            try:
                if client is None:
                    resp = _post_with_deadline(cfg["endpoint"], headers, payload)
                else:
                    resp = client.post(cfg["endpoint"], headers=headers, json=payload)
            except (httpx.TimeoutException, TimeoutError):
                last_error = "timeout"
                last_cooldown = TRANSIENT_COOLDOWN_S
                if attempt < retries:
                    continue
                latency_ms = int((time.monotonic() - started) * 1000)
                _record_failure(
                    provider, last_error, cooldown_seconds=last_cooldown, latency_ms=latency_ms
                )
                return AIProviderResponse(
                    ok=False,
                    provider_used=provider,
                    model_used=cfg["model"],
                    error_code=last_error,
                    latency_ms=latency_ms,
                    provider_status=_current_overall_status(),
                )
            except httpx.HTTPError:
                last_error = "network_error"
                last_cooldown = TRANSIENT_COOLDOWN_S
                if attempt < retries:
                    continue
                latency_ms = int((time.monotonic() - started) * 1000)
                _record_failure(
                    provider, last_error, cooldown_seconds=last_cooldown, latency_ms=latency_ms
                )
                return AIProviderResponse(
                    ok=False,
                    provider_used=provider,
                    model_used=cfg["model"],
                    error_code=last_error,
                    latency_ms=latency_ms,
                    provider_status=_current_overall_status(),
                )

            latency_ms = int((time.monotonic() - started) * 1000)

            if resp.status_code != 200:
                if has_images and resp.status_code in (400, 415, 422):
                    if _looks_like_vision_unsupported(resp.text.lower()[:2000]):
                        _record_failure(
                            provider,
                            "vision_unsupported",
                            mark_vision_unsupported=True,
                            latency_ms=latency_ms,
                        )
                        return AIProviderResponse(
                            ok=False,
                            provider_used=provider,
                            model_used=cfg["model"],
                            error_code="vision_unsupported",
                            latency_ms=latency_ms,
                            http_status=resp.status_code,
                            provider_status=_current_overall_status(),
                        )

                err_code, cooldown_s, retryable = _classify_http_status(resp)
                if retryable and attempt < retries:
                    last_error = err_code
                    last_cooldown = cooldown_s
                    continue
                _record_failure(
                    provider, err_code, cooldown_seconds=cooldown_s, latency_ms=latency_ms
                )
                return AIProviderResponse(
                    ok=False,
                    provider_used=provider,
                    model_used=cfg["model"],
                    error_code=err_code,
                    latency_ms=latency_ms,
                    http_status=resp.status_code,
                    provider_status=_current_overall_status(),
                )

            try:
                data = resp.json()
                if not isinstance(data, dict):
                    raise ValueError("Expected a response object")
            except ValueError:
                _record_failure(
                    provider,
                    "malformed_response",
                    cooldown_seconds=TRANSIENT_COOLDOWN_S,
                    latency_ms=latency_ms,
                )
                return AIProviderResponse(
                    ok=False,
                    provider_used=provider,
                    model_used=cfg["model"],
                    error_code="malformed_response",
                    latency_ms=latency_ms,
                    http_status=resp.status_code,
                    provider_status=_current_overall_status(),
                )

            prompt_feedback = data.get("promptFeedback")
            if isinstance(prompt_feedback, dict) and prompt_feedback.get("blockReason"):
                _record_failure(provider, "policy_refusal", cooldown_seconds=0, latency_ms=latency_ms)
                return AIProviderResponse(
                    ok=False,
                    provider_used=provider,
                    model_used=cfg["model"],
                    refused=True,
                    error_code="policy_refusal",
                    latency_ms=latency_ms,
                    http_status=resp.status_code,
                    provider_status=_current_overall_status(),
                )

            candidates = data.get("candidates")
            if not isinstance(candidates, list) or not candidates:
                _record_failure(
                    provider,
                    "malformed_response",
                    cooldown_seconds=TRANSIENT_COOLDOWN_S,
                    latency_ms=latency_ms,
                )
                return AIProviderResponse(
                    ok=False,
                    provider_used=provider,
                    model_used=cfg["model"],
                    error_code="malformed_response",
                    latency_ms=latency_ms,
                    http_status=resp.status_code,
                    provider_status=_current_overall_status(),
                )

            candidate = candidates[0] if isinstance(candidates[0], dict) else {}
            finish_reason = str(candidate.get("finishReason") or "").upper()
            if finish_reason in _GEMINI_REFUSAL_REASONS:
                _record_failure(provider, "policy_refusal", cooldown_seconds=0, latency_ms=latency_ms)
                return AIProviderResponse(
                    ok=False,
                    provider_used=provider,
                    model_used=cfg["model"],
                    refused=True,
                    error_code="policy_refusal",
                    latency_ms=latency_ms,
                    http_status=resp.status_code,
                    provider_status=_current_overall_status(),
                )

            parts = (
                candidate.get("content", {}).get("parts", [])
                if isinstance(candidate.get("content"), dict)
                else []
            )
            text = "\n".join(
                str(p.get("text", ""))
                for p in (parts if isinstance(parts, list) else [])
                if isinstance(p, dict) and isinstance(p.get("text"), str) and not p.get("thought")
            )
            cleaned = _strip_reasoning(text)
            if not cleaned:
                _record_failure(
                    provider,
                    "malformed_response",
                    cooldown_seconds=TRANSIENT_COOLDOWN_S,
                    latency_ms=latency_ms,
                )
                return AIProviderResponse(
                    ok=False,
                    provider_used=provider,
                    model_used=cfg["model"],
                    error_code="malformed_response",
                    latency_ms=latency_ms,
                    http_status=resp.status_code,
                    provider_status=_current_overall_status(),
                )

            _record_success(provider, latency_ms=latency_ms, used_vision=has_images)
            return AIProviderResponse(
                ok=True,
                text=cleaned,
                provider_used=provider,
                model_used=cfg["model"],
                used_vision=has_images,
                latency_ms=latency_ms,
                http_status=resp.status_code,
                provider_status=_current_overall_status(),
            )

    _record_failure(provider, last_error, cooldown_seconds=last_cooldown)
    return AIProviderResponse(
        ok=False,
        provider_used=provider,
        model_used=cfg["model"],
        error_code=last_error,
        provider_status=_current_overall_status(),
    )


# ---------------------------------------------------------------------------
# Public generation entry points
# ---------------------------------------------------------------------------


def generate_text(
    messages: Sequence[Dict[str, str]],
    *,
    system_prompt: str = "",
    temperature: float = 0.2,
    max_tokens: int = 800,
    redact: bool = True,
) -> AIProviderResponse:
    """Generate plain-text completion via Google Gemini."""
    sys_clean = redact_sensitive_text(system_prompt) if redact else system_prompt
    system_parts: List[str] = [sys_clean] if sys_clean.strip() else []
    gemini_contents: List[Dict[str, Any]] = []

    for msg in messages:
        role = str(msg.get("role") or "user").lower()
        raw_content = str(msg.get("content") or "")
        content = redact_sensitive_text(raw_content) if redact else raw_content
        if not content.strip():
            continue
        if role == "system":
            system_parts.append(content)
            continue
        mapped_role = "model" if role in ("assistant", "model") else "user"
        gemini_contents.append(
            {
                "role": mapped_role,
                "parts": [{"text": content}],
            }
        )

    if not gemini_contents:
        return AIProviderResponse(
            ok=False,
            provider_used="none",
            error_code="invalid_request",
            provider_status=_current_overall_status(),
            redaction_applied=redact,
        )

    res = _call_gemini(
        system_prompt="\n\n".join(system_parts),
        contents=gemini_contents,
        temperature=temperature,
        max_tokens=max_tokens,
        json_mode=False,
        has_images=False,
        bounded=True,
    )
    res.redaction_applied = redact
    if res.ok or res.refused:
        return res

    return AIProviderResponse(
        ok=False,
        provider_used="none",
        error_code=res.error_code,
        http_status=res.http_status,
        latency_ms=res.latency_ms,
        provider_status=res.provider_status,
        redaction_applied=redact,
    )


def generate_structured(
    *,
    system_prompt: str,
    user_text: str,
    schema: Type[T],
    images: Optional[Sequence[ImageInput]] = None,
    temperature: float = 0.0,
    max_tokens: int = 1600,
    redact: bool = True,
) -> AIProviderResponse:
    """Generate and validate a Pydantic-constrained JSON object from text and/or images.

    Never merges partial answers and never bypasses policy refusals.
    """
    sys_clean = redact_sensitive_text(system_prompt) if redact else system_prompt
    text_clean = redact_sensitive_text(user_text) if redact else user_text
    img_list = list(images or [])
    has_images = len(img_list) > 0

    gemini_parts: List[Dict[str, Any]] = [{"text": text_clean}]
    for img in img_list:
        gemini_parts.append(
            {
                "inline_data": {
                    "mime_type": img.mime_type,
                    "data": img.to_base64(),
                }
            }
        )
    gemini_contents = [{"role": "user", "parts": gemini_parts}]

    def _validate_outcome(res: AIProviderResponse) -> AIProviderResponse:
        if not res.ok:
            return res
        raw_obj = _extract_json_object(res.text or "")
        if not isinstance(raw_obj, dict):
            _record_failure(
                "gemini",
                "malformed_response",
                cooldown_seconds=TRANSIENT_COOLDOWN_S,
            )
            return AIProviderResponse(
                ok=False,
                provider_used="none",
                model_used=res.model_used,
                used_vision=res.used_vision,
                error_code="malformed_response",
                latency_ms=res.latency_ms,
                provider_status=_current_overall_status(),
                redaction_applied=redact,
            )
        try:
            validated = schema.model_validate(raw_obj)
        except ValidationError:
            _record_failure("gemini", "schema_validation_failed", cooldown_seconds=0)
            return AIProviderResponse(
                ok=False,
                provider_used="none",
                model_used=res.model_used,
                used_vision=res.used_vision,
                error_code="schema_validation_failed",
                latency_ms=res.latency_ms,
                provider_status=_current_overall_status(),
                redaction_applied=redact,
            )
        res.parsed = validated
        res.redaction_applied = redact
        return res

    res = _call_gemini(
        system_prompt=sys_clean,
        contents=gemini_contents,
        temperature=temperature,
        max_tokens=max_tokens,
        json_mode=True,
        has_images=has_images,
    )
    if res.refused:
        res.redaction_applied = redact
        return res
    checked = _validate_outcome(res)
    if checked.ok:
        return checked

    return AIProviderResponse(
        ok=False,
        provider_used="none",
        used_vision=has_images,
        error_code=checked.error_code,
        provider_status=_current_overall_status(),
        redaction_applied=redact,
    )


# ---------------------------------------------------------------------------
# Manual-only diagnostics (never called on startup or /status)
# ---------------------------------------------------------------------------


def diagnose_providers() -> Dict[str, Any]:
    """Explicit manual Gemini connectivity check sending a trivial non-sensitive probe.

    Do NOT invoke automatically at app startup or inside GET /api/chat/status.
    """
    results: Dict[str, Dict[str, Any]] = {}
    cfg = _get_provider_config("gemini")
    if cfg["configured"]:
        res = _call_gemini(
            system_prompt="",
            contents=[{"role": "user", "parts": [{"text": "Reply with OK only."}]}],
            temperature=0.0,
            max_tokens=128,
            json_mode=False,
            has_images=False,
            bounded=True,
            probe=True,
        )
        results["gemini"] = {
            "configured": True,
            "ok": res.ok,
            "model": cfg["model"],
            "latency_ms": res.latency_ms,
            "error_code": res.error_code,
            "http_status": res.http_status,
            "refused": res.refused,
        }
    else:
        results["gemini"] = {
            "configured": False,
            "ok": False,
            "model": cfg["model"],
            "latency_ms": None,
            "error_code": cfg["config_error"] or "not_configured",
            "http_status": None,
            "refused": False,
        }

    for outcome in results.values():
        outcome["key_format_mismatch"] = cfg["key_format_mismatch"]
        outcome.setdefault("http_status", None)

    return {
        "checked_at": _iso_utc(_utc_now()),
        "results": results,
        "status": get_provider_status(),
    }
