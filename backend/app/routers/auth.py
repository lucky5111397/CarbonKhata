"""Authentication, session context, preferences, and isolated demo sandbox routes."""

from __future__ import annotations

import hmac
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session as ORMSession

from ..config import get_settings
from ..db.base import new_uuid
from ..db.models import (
    Document,
    DocumentStorageStatus,
    Facility,
    MemberRole,
    Membership,
    MembershipStatus,
    Organisation,
    ReportingPeriod,
    Session as DBSession,
    User,
)
from ..db.session import get_db
from ..models.schemas import (
    AuthMeResponse,
    CsrfResponse,
    DemoActionResponse,
    FacilityOut,
    LoginRequest,
    OrgSummary,
    PreferencesUpdateRequest,
    SignupRequest,
    SwitchContextRequest,
    UserSummary,
)
from ..security.audit import log_audit_event
from ..security.auth import (
    CSRF_COOKIE_NAME,
    CSRF_HEADER_NAME,
    SESSION_COOKIE_NAME,
    assert_org_access,
    clear_auth_cookies,
    create_session,
    generate_opaque_token,
    get_active_membership,
    get_current_session,
    get_current_user,
    get_optional_session,
    get_optional_user,
    hash_password,
    hash_token,
    issue_csrf_token,
    needs_rehash,
    require_csrf,
    revoke_session,
    set_auth_cookies,
    set_csrf_cookie,
    validate_password_strength,
    verify_password,
)
from ..services.demo_seed import reset_demo_workspace, seed_demo_workspace
from ..services.document_storage import DocumentStorageError, delete_document

router = APIRouter(prefix="/auth", tags=["Authentication & Session"])

_ROLE_PERMISSIONS = {
    MemberRole.OWNER.value: [
        "org:manage",
        "facilities:manage",
        "periods:manage",
        "members:manage",
        "invitations:manage",
        "buyer_relationships:manage",
        "audit_events:read",
        "ledger:read",
        "ledger:write",
        "documents:read",
        "documents:write",
        "factors:read",
        "factors:manage",
        "planning:read",
        "planning:manage",
        "reports:read_internal",
        "reports:create",
        "reports:approve",
        "reports:share",
        "grants:manage",
        "clarifications:reply",
        "demo:reset",
        "ai:diagnose",
    ],
    MemberRole.OPERATOR.value: [
        "periods:manage_scoped",
        "ledger:read",
        "ledger:write",
        "documents:read",
        "documents:write",
        "factors:read",
        "reports:read_internal",
        "reports:create",
        "clarifications:reply",
    ],
    MemberRole.BUYER_REVIEWER.value: [
        "buyer_portal:read",
        "buyer_reports:read_consented",
        "buyer_rollup:read",
        "clarifications:ask",
    ],
}


def _verify_csrf_for_auth_entry(request: Request, session_obj: Optional[DBSession]) -> None:
    """Protect auth entry endpoints against CSRF when cookies are already active."""
    has_session_cookie = bool(request.cookies.get(SESSION_COOKIE_NAME))
    has_csrf_cookie = bool(request.cookies.get(CSRF_COOKIE_NAME))
    if not has_session_cookie and not has_csrf_cookie:
        return
    cookie_token = request.cookies.get(CSRF_COOKIE_NAME) or ""
    header_token = request.headers.get(CSRF_HEADER_NAME) or ""
    if not cookie_token or not header_token or not hmac.compare_digest(cookie_token, header_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your session could not be verified. Refresh the page and try again.",
        )
    if session_obj is not None and not hmac.compare_digest(
        hash_token(header_token), session_obj.csrf_token_hash
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your session could not be verified. Refresh the page and try again.",
        )


def _list_accessible_facilities(
    db: ORMSession,
    org_id: str,
    membership: Optional[Membership],
) -> List[Facility]:
    if membership is None or membership.role == MemberRole.BUYER_REVIEWER.value:
        return []
    stmt = select(Facility).where(Facility.org_id == org_id).order_by(Facility.created_at.asc())
    facilities = list(db.scalars(stmt).all())
    if membership.role == MemberRole.OPERATOR.value:
        scope = membership.facility_scope_json
        if not isinstance(scope, list):
            return []
        scope_set = set(scope)
        return [f for f in facilities if f.id in scope_set]
    return facilities


def _build_me_response(db: ORMSession, user: User, session_obj: DBSession) -> AuthMeResponse:
    memberships = list(
        db.scalars(
            select(Membership).where(
                Membership.user_id == user.id,
                Membership.status == MembershipStatus.ACTIVE.value,
            )
        ).all()
    )
    orgs_out: List[OrgSummary] = []
    membership_by_org: dict[str, Membership] = {}
    for m in memberships:
        org = db.get(Organisation, m.org_id)
        if org is None:
            continue
        membership_by_org[org.id] = m
        is_buyer = m.role == MemberRole.BUYER_REVIEWER.value
        orgs_out.append(
            OrgSummary(
                id=org.id,
                name=org.name,
                industry=org.industry,
                state=org.state,
                currency=org.currency,
                electricity_tariff_inr=(
                    None
                    if is_buyer or org.electricity_tariff_inr is None
                    else float(org.electricity_tariff_inr)
                ),
                available_budget_inr=(
                    None
                    if is_buyer or org.available_budget_inr is None
                    else float(org.available_budget_inr)
                ),
                is_demo_sandbox=org.is_demo_sandbox,
                onboarding_completed=org.onboarding_completed,
                role=m.role,
                version=org.version,
            )
        )

    active_org: Optional[OrgSummary] = None
    active_membership: Optional[Membership] = None
    if session_obj.active_org_id and session_obj.active_org_id in membership_by_org:
        active_membership = membership_by_org[session_obj.active_org_id]
        active_org = next((o for o in orgs_out if o.id == session_obj.active_org_id), None)
    elif orgs_out:
        active_org = orgs_out[0]
        active_membership = membership_by_org[active_org.id]

    facilities_out: List[FacilityOut] = []
    active_facility: Optional[FacilityOut] = None
    if active_org is not None and active_membership is not None:
        facilities = _list_accessible_facilities(db, active_org.id, active_membership)
        facilities_out = [FacilityOut.model_validate(f) for f in facilities]
        if session_obj.active_facility_id:
            active_facility = next(
                (f for f in facilities_out if f.id == session_obj.active_facility_id),
                None,
            )
        if active_facility is None and facilities_out:
            active_facility = facilities_out[0]

    role = active_membership.role if active_membership is not None else None
    permissions = list(_ROLE_PERMISSIONS.get(role, [])) if role else []

    return AuthMeResponse(
        user=UserSummary.model_validate(user),
        orgs=orgs_out,
        active_org=active_org,
        active_facility=active_facility,
        role=role,
        facilities=facilities_out,
        permissions=permissions,
    )


@router.get("/csrf", response_model=CsrfResponse)
def get_csrf_token(
    request: Request,
    response: Response,
    session_obj: Optional[DBSession] = Depends(get_optional_session),
    db: ORMSession = Depends(get_db),
) -> CsrfResponse:
    """Return the active double-submit token or issue a replacement if needed."""
    cookie_token = request.cookies.get(CSRF_COOKIE_NAME)
    if session_obj is not None and cookie_token and hmac.compare_digest(
        hash_token(cookie_token), session_obj.csrf_token_hash
    ):
        return CsrfResponse(csrf_token=cookie_token)

    token = issue_csrf_token()
    if session_obj is not None:
        session_obj.csrf_token_hash = hash_token(token)
        db.commit()
    set_csrf_cookie(response, token, settings=get_settings())
    return CsrfResponse(csrf_token=token)


@router.post("/signup", response_model=AuthMeResponse, status_code=status.HTTP_201_CREATED)
def signup(
    payload: SignupRequest,
    request: Request,
    response: Response,
    existing_session: Optional[DBSession] = Depends(get_optional_session),
    db: ORMSession = Depends(get_db),
) -> AuthMeResponse:
    """Create a user, their organisation, owner membership, optional default facility, and session."""
    _verify_csrf_for_auth_entry(request, existing_session)
    try:
        validate_password_strength(payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    existing_user = db.scalar(select(User).where(User.email == payload.email))
    if existing_user is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        preferred_language=payload.preferred_language,
        is_active=True,
    )
    db.add(user)
    db.flush()

    org = Organisation(
        name=payload.org_name.strip(),
        industry=payload.industry.strip() if payload.industry else None,
        state=payload.state.strip() if payload.state else None,
        currency="INR",
        is_demo_sandbox=False,
        onboarding_completed=False,
        version=1,
    )
    db.add(org)
    db.flush()

    membership = Membership(
        org_id=org.id,
        user_id=user.id,
        role=MemberRole.OWNER.value,
        facility_scope_json=None,
        status=MembershipStatus.ACTIVE.value,
    )
    db.add(membership)
    db.flush()

    facility: Optional[Facility] = None
    fac_name = payload.default_facility_name or payload.facility_name
    if fac_name and fac_name.strip():
        facility = Facility(
            org_id=org.id,
            name=fac_name.strip(),
            code=payload.default_facility_code.strip() if payload.default_facility_code else None,
            state=org.state,
            industry=org.industry,
            active=True,
            version=1,
        )
        db.add(facility)
        db.flush()

    if existing_session is not None:
        revoke_session(db, existing_session)

    session_obj, raw_session, raw_csrf = create_session(
        db,
        user,
        active_org_id=org.id,
        active_facility_id=facility.id if facility else None,
    )
    log_audit_event(
        db,
        action="auth.signup",
        entity_type="organisation",
        entity_id=org.id,
        org_id=org.id,
        facility_id=facility.id if facility else None,
        actor_user_id=user.id,
        summary_safe="New user account and organisation registered.",
    )
    db.commit()
    set_auth_cookies(response, raw_session, raw_csrf, settings=get_settings())
    return _build_me_response(db, user, session_obj)


@router.post("/login", response_model=AuthMeResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    existing_session: Optional[DBSession] = Depends(get_optional_session),
    db: ORMSession = Depends(get_db),
) -> AuthMeResponse:
    """Authenticate an existing account with Argon2id password verification."""
    _verify_csrf_for_auth_entry(request, existing_session)

    user = db.scalar(select(User).where(User.email == payload.email))
    if user is None or not user.is_active or not verify_password(user.password_hash, payload.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)

    memberships = list(
        db.scalars(
            select(Membership).where(
                Membership.user_id == user.id,
                Membership.status == MembershipStatus.ACTIVE.value,
            )
        ).all()
    )
    active_org_id: Optional[str] = None
    active_facility_id: Optional[str] = None
    if memberships:
        chosen = memberships[0]
        active_org_id = chosen.org_id
        facilities = _list_accessible_facilities(db, chosen.org_id, chosen)
        if facilities:
            active_facility_id = facilities[0].id

    if existing_session is not None:
        revoke_session(db, existing_session)

    session_obj, raw_session, raw_csrf = create_session(
        db,
        user,
        active_org_id=active_org_id,
        active_facility_id=active_facility_id,
    )
    log_audit_event(
        db,
        action="auth.login",
        entity_type="user",
        entity_id=user.id,
        org_id=active_org_id,
        actor_user_id=user.id,
        summary_safe="User signed in.",
    )
    db.commit()
    set_auth_cookies(response, raw_session, raw_csrf, settings=get_settings())
    return _build_me_response(db, user, session_obj)


@router.post("/logout")
def logout(
    response: Response,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> dict:
    """Revoke the current server-side session and clear auth cookies."""
    revoke_session(db, session_obj)
    log_audit_event(
        db,
        action="auth.logout",
        entity_type="user",
        entity_id=user.id,
        org_id=session_obj.active_org_id,
        actor_user_id=user.id,
        summary_safe="User signed out.",
    )
    db.commit()
    clear_auth_cookies(response, settings=get_settings())
    return {"status": "logged_out"}


@router.get("/me", response_model=AuthMeResponse)
def get_me(
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    db: ORMSession = Depends(get_db),
) -> AuthMeResponse:
    """Return authenticated user profile, memberships, active workspace, and permissions."""
    return _build_me_response(db, user, session_obj)


@router.patch("/preferences", response_model=AuthMeResponse)
def update_preferences(
    payload: PreferencesUpdateRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> AuthMeResponse:
    """Update user language preference ('en' or 'hi')."""
    user.preferred_language = payload.preferred_language
    db.commit()
    db.refresh(user)
    return _build_me_response(db, user, session_obj)


@router.post("/switch-context", response_model=AuthMeResponse)
def switch_context(
    payload: SwitchContextRequest,
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> AuthMeResponse:
    """Switch active organisation and optional facility after verifying membership and scope."""
    membership = assert_org_access(db, user, payload.org_id)
    selected_facility_id: Optional[str] = None

    if payload.facility_id is not None:
        if membership.role == MemberRole.BUYER_REVIEWER.value:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Buyer reviewers cannot switch to supplier facilities.",
            )
        accessible = _list_accessible_facilities(db, payload.org_id, membership)
        match = next((f for f in accessible if f.id == payload.facility_id), None)
        if match is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Facility is not accessible in this organisation.",
            )
        selected_facility_id = match.id
    elif membership.role != MemberRole.BUYER_REVIEWER.value:
        accessible = _list_accessible_facilities(db, payload.org_id, membership)
        if accessible:
            selected_facility_id = accessible[0].id

    session_obj.active_org_id = payload.org_id
    session_obj.active_facility_id = selected_facility_id
    db.commit()
    return _build_me_response(db, user, session_obj)


@router.post("/demo/enter", response_model=AuthMeResponse)
def enter_demo_sandbox(
    request: Request,
    response: Response,
    existing_session: Optional[DBSession] = Depends(get_optional_session),
    existing_user: Optional[User] = Depends(get_optional_user),
    db: ORMSession = Depends(get_db),
) -> AuthMeResponse:
    """Create or enter caller's own isolated Kanpur Metal Works demo sandbox workspace."""
    _verify_csrf_for_auth_entry(request, existing_session)

    created_new_session = False
    user = existing_user
    if user is None:
        # Isolated guest sandbox account with a random CSPRNG unguessable password.
        guest_id = new_uuid()
        user = User(
            email=f"demo-{guest_id}@sandbox.carbonkhata.local",
            password_hash=hash_password(generate_opaque_token(32)),
            full_name="Demo Sandbox Owner",
            preferred_language="en",
            is_active=True,
        )
        db.add(user)
        db.flush()
        created_new_session = True

    demo_org = seed_demo_workspace(db, user)
    facility = db.scalar(
        select(Facility)
        .where(Facility.org_id == demo_org.id)
        .order_by(Facility.created_at.asc())
    )
    period = (
        db.scalar(
            select(ReportingPeriod)
            .where(ReportingPeriod.org_id == demo_org.id, ReportingPeriod.facility_id == facility.id)
            .order_by(ReportingPeriod.start_date.desc())
        )
        if facility is not None
        else None
    )

    if created_new_session or existing_session is None:
        session_obj, raw_session, raw_csrf = create_session(
            db,
            user,
            active_org_id=demo_org.id,
            active_facility_id=facility.id if facility else None,
        )
        db.commit()
        set_auth_cookies(response, raw_session, raw_csrf, settings=get_settings())
    else:
        existing_session.active_org_id = demo_org.id
        existing_session.active_facility_id = facility.id if facility else None
        session_obj = existing_session
        db.commit()

    return _build_me_response(db, user, session_obj)


@router.post("/demo/reset", response_model=AuthMeResponse)
def reset_demo_sandbox(
    session_obj: DBSession = Depends(get_current_session),
    user: User = Depends(get_current_user),
    _: None = Depends(require_csrf),
    db: ORMSession = Depends(get_db),
) -> AuthMeResponse:
    """Owner-only reset of the caller's isolated Kanpur Metal Works demo sandbox org."""
    org_id = session_obj.active_org_id
    if not org_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No active organisation.")

    assert_org_access(db, user, org_id, allowed_roles=[MemberRole.OWNER])
    org = db.get(Organisation, org_id)
    if org is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organisation not found.")
    if not org.is_demo_sandbox or org.demo_owner_user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the owner of an isolated demo sandbox workspace may reset it.",
        )

    # Remove stored disk files for this demo org before wiping DB rows.
    docs = list(
        db.scalars(
            select(Document).where(
                Document.org_id == org.id,
                Document.storage_status == DocumentStorageStatus.STORED.value,
            )
        ).all()
    )
    for doc in docs:
        try:
            delete_document(doc.stored_filename)
        except DocumentStorageError:
            pass

    try:
        reset_demo_workspace(db, org.id, user)
    except (PermissionError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))

    facility = db.scalar(
        select(Facility)
        .where(Facility.org_id == org.id)
        .order_by(Facility.created_at.asc())
    )
    session_obj.active_facility_id = facility.id if facility else None
    db.commit()
    return _build_me_response(db, user, session_obj)
