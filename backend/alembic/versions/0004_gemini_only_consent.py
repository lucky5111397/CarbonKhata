"""Migrate document consent modes to Google Gemini as the sole AI provider.

Revision ID: 0004_gemini_only_consent
Revises: 0003_phase2_targets_financing_passport
Create Date: 2026-12-30
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager

import sqlalchemy as sa
from alembic import op

revision: str = "0004_gemini_only_consent"
down_revision: str | None = "0003_phase2_targets_financing_passport"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OLD_CONSENT_CHECK = (
    "consent_mode IN ('local_only', 'amd_only', 'amd_with_gemini_fallback')"
)
_NEW_CONSENT_CHECK = "consent_mode IN ('local_only', 'gemini_only')"
_CONSENT_CONSTRAINT = "ck_documents_document_consent_mode"


@contextmanager
def _sqlite_disable_foreign_keys() -> Iterator[None]:
    """Disable SQLite FK enforcement around batch table recreation."""
    ctx = op.get_context()
    if ctx.as_sql or ctx.dialect.name != "sqlite":
        yield
        return

    bind = op.get_bind()
    prev = bind.exec_driver_sql("PRAGMA foreign_keys").scalar()
    with ctx.autocommit_block():
        bind.exec_driver_sql("PRAGMA foreign_keys=OFF")
        try:
            yield
            violations = bind.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
            if violations:
                raise RuntimeError(
                    f"SQLite foreign_key_check failed after migration: {violations}"
                )
        finally:
            if prev:
                bind.exec_driver_sql("PRAGMA foreign_keys=ON")


def upgrade() -> None:
    with _sqlite_disable_foreign_keys():
        with op.batch_alter_table("documents") as batch_op:
            batch_op.drop_constraint(op.f(_CONSENT_CONSTRAINT), type_="check")

        op.execute(
            sa.text(
                "UPDATE documents SET consent_mode = 'gemini_only' "
                "WHERE consent_mode IN ('amd_only', 'amd_with_gemini_fallback')"
            )
        )

        with op.batch_alter_table("documents") as batch_op:
            batch_op.create_check_constraint(
                op.f(_CONSENT_CONSTRAINT), _NEW_CONSENT_CHECK
            )


def downgrade() -> None:
    with _sqlite_disable_foreign_keys():
        with op.batch_alter_table("documents") as batch_op:
            batch_op.drop_constraint(op.f(_CONSENT_CONSTRAINT), type_="check")

        op.execute(
            sa.text(
                "UPDATE documents SET consent_mode = 'amd_with_gemini_fallback' "
                "WHERE consent_mode = 'gemini_only'"
            )
        )

        with op.batch_alter_table("documents") as batch_op:
            batch_op.create_check_constraint(
                op.f(_CONSENT_CONSTRAINT), _OLD_CONSENT_CHECK
            )
