"""Manual owner account bootstrap CLI.

Usage (run explicitly from backend/):
    venv\\Scripts\\python.exe scripts\\create_owner.py --email owner@example.com --name "Owner Name" --org-name "My Works"

Optional flags:
    --facility-name "Main Plant"   Create an initial primary facility
    --language en|hi               Preferred UI language (default: en)
    --password-stdin               Read password from stdin instead of getpass prompt

No default password exists and passwords are never echoed or logged.
"""

from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

from sqlalchemy import select

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.models import (  # noqa: E402
    Facility,
    MemberRole,
    Membership,
    MembershipStatus,
    Organisation,
    PreferredLanguage,
    User,
)
from app.db.session import SessionLocal  # noqa: E402
from app.security.audit import log_audit_event  # noqa: E402
from app.security.auth import hash_password, validate_password_strength  # noqa: E402


def _read_password(use_stdin: bool) -> str:
    if use_stdin:
        return sys.stdin.readline().rstrip("\r\n")
    first = getpass.getpass("Password (min 8 chars): ")
    second = getpass.getpass("Confirm password: ")
    if first != second:
        raise ValueError("Passwords do not match.")
    return first


def main() -> int:
    parser = argparse.ArgumentParser(description="Create an owner user and organisation.")
    parser.add_argument("--email", required=True, help="Owner email address")
    parser.add_argument("--name", required=True, help="Owner full name")
    parser.add_argument("--org-name", required=True, help="Organisation name")
    parser.add_argument("--facility-name", default=None, help="Optional initial facility name")
    parser.add_argument(
        "--language",
        choices=[PreferredLanguage.EN.value, PreferredLanguage.HI.value],
        default=PreferredLanguage.EN.value,
        help="Preferred UI language",
    )
    parser.add_argument(
        "--password-stdin",
        action="store_true",
        help="Read password from stdin instead of interactive prompt",
    )
    args = parser.parse_args()

    email = args.email.strip().lower()
    if not email or "@" not in email:
        print("Error: valid --email is required.", file=sys.stderr)
        return 2

    try:
        password = _read_password(args.password_stdin)
        validate_password_strength(password)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    db = SessionLocal()
    try:
        existing = db.scalar(select(User).where(User.email == email))
        if existing is not None:
            print("Error: a user with that email already exists.", file=sys.stderr)
            return 1

        user = User(
            email=email,
            password_hash=hash_password(password),
            full_name=args.name.strip(),
            preferred_language=args.language,
            is_active=True,
        )
        db.add(user)
        db.flush()

        org = Organisation(
            name=args.org_name.strip(),
            currency="INR",
            is_demo_sandbox=False,
            onboarding_completed=False,
            version=1,
        )
        db.add(org)
        db.flush()

        db.add(
            Membership(
                org_id=org.id,
                user_id=user.id,
                role=MemberRole.OWNER.value,
                facility_scope_json=None,
                status=MembershipStatus.ACTIVE.value,
            )
        )

        facility_id: str | None = None
        if args.facility_name and args.facility_name.strip():
            facility = Facility(
                org_id=org.id,
                name=args.facility_name.strip(),
                active=True,
                version=1,
            )
            db.add(facility)
            db.flush()
            facility_id = facility.id

        log_audit_event(
            db,
            action="cli.owner_created",
            entity_type="organisation",
            entity_id=org.id,
            org_id=org.id,
            facility_id=facility_id,
            actor_user_id=user.id,
            summary_safe="Bootstrapped owner account and organisation via CLI.",
        )
        db.commit()
        print(f"Created owner user_id={user.id}, org_id={org.id}.")
        return 0
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
