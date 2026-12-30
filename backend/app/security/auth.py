"""Authentication, Argon2id password hashing, CSRF protection, and RBAC guards."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta, timezone
from typing import Any

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session as ORMSession

from ..config import Settings, get_settings
from ..db.base import utc_now
from ..db.models import (
    Facility,
    MemberRole,
    Membership,
    MembershipStatus,
    Session as DBSession,
    User,
)
from ..db.session import get_db

SESSION_COOKIE_NAME = "ck_session"
CSRF_COOKIE_NAME = "ck_csrf"
CSRF_HEADER_NAME = "X-CSRF-Token"

_STATE_CHANGING_METHODS: frozenset[str] = frozenset({"POST", "PUT", "PATCH", "DELETE"})

_password_hasher = PasswordHasher(
    time_cost=2,
    memory_cost=65536,
    parallelism=4,
    type=Type.ID,
)


# ---------------------------------------------------------------------------
# Password & token primitives
# ---------------------------------------------------------------------------


def validate_password_strength(password: str) -> None:
    if not isinstance(password, str) or len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    if len(password) > 256:
        raise ValueError("Password must be at most 256 characters long.")


def hash_password(password: str) -> str:
    validate_password_strength(password)
    return _password_hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    if not password_hash or not password:
        return False
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return False


def needs_rehash(password_hash: str) -> bool:
    try:
        return _password_hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return True


def generate_opaque_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def issue_csrf_token() -> str:
    return generate_opaque_token(32)


def generate_invitation_token() -> tuple[str, str]:
    """Return (raw_token_returned_once, sha256_hash_stored_in_db)."""
    raw = generate_opaque_token(32)
    return raw, hash_token(raw)


def verify_invitation_token(raw_token: str, expected_hash: str) -> bool:
    if not raw_token or not expected_hash:
        return False
    return hmac.compare_digest(hash_token(raw_token), expected_hash)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


# ---------------------------------------------------------------------------
# Session lifecycle & cookies
# ---------------------------------------------------------------------------


def create_session(
    db: ORMSession,
    user: User,
    *,
    active_org_id: str | None = None,
    active_facility_id: str | None = None,
    ttl_hours: int | None = None,
) -> tuple[DBSession, str, str]:
    """Create a DB-backed session storing only SHA-256 hashes of session and CSRF tokens."""
    settings = get_settings()
    settings.get_session_secret()
    effective_ttl = ttl_hours if ttl_hours is not None else settings.session_ttl_hours
    raw_session_token = generate_opaque_token(32)
    raw_csrf_token = issue_csrf_token()
    now = utc_now()

    session_obj = DBSession(
        user_id=user.id,
        token_hash=hash_token(raw_session_token),
        active_org_id=active_org_id,
        active_facility_id=active_facility_id,
        csrf_token_hash=hash_token(raw_csrf_token),
        expires_at=now + timedelta(hours=effective_ttl),
    )
    db.add(session_obj)
    db.flush()
    return session_obj, raw_session_token, raw_csrf_token


def set_csrf_cookie(
    response: Response,
    raw_csrf_token: str,
    *,
    settings: Settings | None = None,
) -> None:
    cfg = settings or get_settings()
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=raw_csrf_token,
        httponly=False,
        samesite="lax",
        secure=cfg.cookie_secure,
        path="/",
        max_age=cfg.session_ttl_hours * 3600,
    )


def set_auth_cookies(
    response: Response,
    raw_session_token: str,
    raw_csrf_token: str,
    *,
    settings: Settings | None = None,
) -> None:
    cfg = settings or get_settings()
    max_age = cfg.session_ttl_hours * 3600
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_session_token,
        httponly=True,
        samesite="lax",
        secure=cfg.cookie_secure,
        path="/",
        max_age=max_age,
    )
    set_csrf_cookie(response, raw_csrf_token, settings=cfg)


def clear_auth_cookies(
    response: Response,
    *,
    settings: Settings | None = None,
) -> None:
    cfg = settings or get_settings()
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        samesite="lax",
        secure=cfg.cookie_secure,
    )
    response.delete_cookie(
        key=CSRF_COOKIE_NAME,
        path="/",
        samesite="lax",
        secure=cfg.cookie_secure,
    )


def revoke_session(db: ORMSession, session_obj: DBSession) -> None:
    if session_obj.revoked_at is None:
        session_obj.revoked_at = utc_now()
        db.flush()


def revoke_all_user_sessions(db: ORMSession, user_id: str) -> int:
    stmt = select(DBSession).where(
        DBSession.user_id == user_id,
        DBSession.revoked_at.is_(None),
    )
    sessions = list(db.scalars(stmt).all())
    now = utc_now()
    for sess in sessions:
        sess.revoked_at = now
    db.flush()
    return len(sessions)


# ---------------------------------------------------------------------------
# FastAPI dependencies
# ---------------------------------------------------------------------------


def get_optional_session(
    request: Request,
    db: ORMSession = Depends(get_db),
) -> DBSession | None:
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw_token:
        return None
    token_hash = hash_token(raw_token)
    session_obj = db.scalar(
        select(DBSession).where(
            DBSession.token_hash == token_hash,
            DBSession.revoked_at.is_(None),
        )
    )
    if session_obj is None:
        return None
    if _ensure_utc(session_obj.expires_at) <= utc_now():
        return None
    user = db.get(User, session_obj.user_id)
    if user is None or not user.is_active:
        return None
    return session_obj


def get_current_session(
    session_obj: DBSession | None = Depends(get_optional_session),
) -> DBSession:
    if session_obj is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    return session_obj


def get_optional_user(
    session_obj: DBSession | None = Depends(get_optional_session),
    db: ORMSession = Depends(get_db),
) -> User | None:
    if session_obj is None:
        return None
    user = db.get(User, session_obj.user_id)
    if user is None or not user.is_active:
        return None
    return user


def get_current_user(
    session_obj: DBSession = Depends(get_current_session),
    db: ORMSession = Depends(get_db),
) -> User:
    user = db.get(User, session_obj.user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    return user


def require_csrf(
    request: Request,
    session_obj: DBSession | None = Depends(get_optional_session),
) -> None:
    """Verify double-submit CSRF cookie/header (and session-bound hash when logged in)."""
    if request.method.upper() not in _STATE_CHANGING_METHODS:
        return
    cookie_token = request.cookies.get(CSRF_COOKIE_NAME) or ""
    header_token = request.headers.get(CSRF_HEADER_NAME) or ""
    if not cookie_token or not header_token:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your session could not be verified. Refresh the page and try again.",
        )
    if not hmac.compare_digest(cookie_token, header_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your session could not be verified. Refresh the page and try again.",
        )
    if session_obj is not None:
        if not hmac.compare_digest(hash_token(header_token), session_obj.csrf_token_hash):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Your session could not be verified. Refresh the page and try again.",
            )


# ---------------------------------------------------------------------------
# Authorisation & optimistic concurrency guards
# ---------------------------------------------------------------------------


def get_active_membership(
    db: ORMSession,
    user_id: str,
    org_id: str,
) -> Membership | None:
    return db.scalar(
        select(Membership).where(
            Membership.user_id == user_id,
            Membership.org_id == org_id,
            Membership.status == MembershipStatus.ACTIVE.value,
        )
    )


def assert_org_access(
    db: ORMSession,
    user: User,
    org_id: str,
    *,
    allowed_roles: Iterable[str | MemberRole] | None = None,
) -> Membership:
    membership = get_active_membership(db, user.id, org_id)
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this organisation.",
        )
    if allowed_roles is not None:
        allowed_set = {
            role.value if isinstance(role, MemberRole) else str(role)
            for role in allowed_roles
        }
        if membership.role not in allowed_set:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient role for this action.",
            )
    return membership


def require_org_role(
    allowed_roles: Iterable[str | MemberRole],
) -> Callable[..., Membership]:
    """Dependency factory asserting active org membership with one of allowed_roles."""
    allowed_set = frozenset(
        role.value if isinstance(role, MemberRole) else str(role)
        for role in allowed_roles
    )

    def _dependency(
        session_obj: DBSession = Depends(get_current_session),
        user: User = Depends(get_current_user),
        db: ORMSession = Depends(get_db),
    ) -> Membership:
        if not session_obj.active_org_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No active organisation selected.",
            )
        return assert_org_access(
            db,
            user,
            session_obj.active_org_id,
            allowed_roles=allowed_set,
        )

    return _dependency


def assert_facility_access(
    session_obj: DBSession,
    org_id: str,
    facility_id: str,
    user: User,
    db: ORMSession,
) -> Facility:
    """Verify org membership, role scope, and facility ownership within org_id."""
    if session_obj.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Session does not match authenticated user.",
        )

    membership = assert_org_access(db, user, org_id)
    if membership.role == MemberRole.BUYER_REVIEWER.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Buyer reviewers cannot access supplier facility data.",
        )

    facility = db.scalar(
        select(Facility).where(
            Facility.id == facility_id,
            Facility.org_id == org_id,
        )
    )
    if facility is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Facility not found in organisation.",
        )

    if membership.role == MemberRole.OPERATOR.value:
        scope = membership.facility_scope_json
        if not isinstance(scope, list) or facility_id not in scope:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Operator is not authorised for this facility.",
            )

    return facility


def check_version(entity: Any, expected_version: int) -> None:
    """Enforce optimistic concurrency version check, raising HTTP 409 on conflict."""
    current_version = getattr(entity, "version", None)
    if current_version is None:
        return
    if int(current_version) != int(expected_version):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Version conflict: expected version {expected_version}, "
                f"but current version is {current_version}. Refresh and retry."
            ),
        )
