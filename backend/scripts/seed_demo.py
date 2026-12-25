"""Manual Kanpur Metal Works isolated demo workspace seeder/reset CLI.

Usage (run explicitly from backend/):
    venv\\Scripts\\python.exe scripts\\seed_demo.py --email owner@example.com
    venv\\Scripts\\python.exe scripts\\seed_demo.py --email owner@example.com --reset

Requires an existing user (create one with scripts\\create_owner.py first).
Only creates or resets an isolated `is_demo_sandbox=True` organisation owned by that user.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sqlalchemy import select

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.models import User  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services.demo_seed import reset_demo_workspace, seed_demo_workspace  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Seed or reset the isolated Kanpur Metal Works sample workspace."
    )
    parser.add_argument("--email", required=True, help="Existing owner email address")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Reset the user's existing demo sandbox organisation",
    )
    args = parser.parse_args()

    email = args.email.strip().lower()
    db = SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            print(
                "Error: user not found. Create an account first with scripts/create_owner.py.",
                file=sys.stderr,
            )
            return 1

        org = seed_demo_workspace(db, user)
        if args.reset:
            org = reset_demo_workspace(db, org.id, user)
            action_label = "Reset"
        else:
            action_label = "Seeded/verified"
        db.commit()
        print(f"{action_label} isolated demo workspace org_id={org.id} ({org.name}).")
        return 0
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
