"""Initial CarbonKhata schema (SQLite dev and PostgreSQL compatible).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-23
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _enum(values: list[str], name: str, length: int = 40) -> sa.Enum:
    return sa.Enum(
        *values,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=length,
    )


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("preferred_language", _enum(["en", "hi"], "preferred_language", 8), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
    )
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)

    op.create_table(
        "organisations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("industry", sa.String(length=160), nullable=True),
        sa.Column("state", sa.String(length=120), nullable=True),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("electricity_tariff_inr", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column("available_budget_inr", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("is_demo_sandbox", sa.Boolean(), nullable=False),
        sa.Column("demo_owner_user_id", sa.String(length=36), nullable=True),
        sa.Column("onboarding_completed", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("version >= 1", name=op.f("ck_organisations_version_positive")),
        sa.ForeignKeyConstraint(
            ["demo_owner_user_id"],
            ["users.id"],
            name=op.f("fk_organisations_demo_owner_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organisations")),
    )
    op.create_index(op.f("ix_organisations_demo_owner_user_id"), "organisations", ["demo_owner_user_id"], unique=False)
    op.create_index(op.f("ix_organisations_is_demo_sandbox"), "organisations", ["is_demo_sandbox"], unique=False)

    op.create_table(
        "facilities",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=True),
        sa.Column("state", sa.String(length=120), nullable=True),
        sa.Column("industry", sa.String(length=160), nullable=True),
        sa.Column("grid_region", sa.String(length=120), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("version >= 1", name=op.f("ck_facilities_version_positive")),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organisations.id"],
            name=op.f("fk_facilities_org_id_organisations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_facilities")),
        sa.UniqueConstraint("org_id", "code", name="uq_facilities_org_code"),
        sa.UniqueConstraint("org_id", "name", name="uq_facilities_org_name"),
    )
    op.create_index(op.f("ix_facilities_org_id"), "facilities", ["org_id"], unique=False)

    op.create_table(
        "sessions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("active_org_id", sa.String(length=36), nullable=True),
        sa.Column("active_facility_id", sa.String(length=36), nullable=True),
        sa.Column("csrf_token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["active_facility_id"],
            ["facilities.id"],
            name=op.f("fk_sessions_active_facility_id_facilities"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["active_org_id"],
            ["organisations.id"],
            name=op.f("fk_sessions_active_org_id_organisations"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_sessions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sessions")),
    )
    op.create_index(op.f("ix_sessions_expires_at"), "sessions", ["expires_at"], unique=False)
    op.create_index(op.f("ix_sessions_token_hash"), "sessions", ["token_hash"], unique=True)
    op.create_index(op.f("ix_sessions_user_id"), "sessions", ["user_id"], unique=False)

    op.create_table(
        "memberships",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("role", _enum(["owner", "operator", "buyer_reviewer"], "member_role", 24), nullable=False),
        sa.Column("facility_scope_json", sa.JSON(), nullable=True),
        sa.Column(
            "status",
            _enum(["active", "invited", "suspended", "revoked"], "membership_status", 24),
            nullable=False,
        ),
        sa.Column("invited_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["invited_by_user_id"],
            ["users.id"],
            name=op.f("fk_memberships_invited_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organisations.id"],
            name=op.f("fk_memberships_org_id_organisations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_memberships_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_memberships")),
        sa.UniqueConstraint("org_id", "user_id", name="uq_memberships_org_user"),
    )
    op.create_index(op.f("ix_memberships_org_id"), "memberships", ["org_id"], unique=False)
    op.create_index(op.f("ix_memberships_user_id"), "memberships", ["user_id"], unique=False)

    op.create_table(
        "reporting_periods",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("facility_id", sa.String(length=36), nullable=False),
        sa.Column("label", sa.String(length=100), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("month", sa.Integer(), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("production_quantity", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column("production_unit", sa.String(length=64), nullable=True),
        sa.Column("electricity_tariff_inr", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column(
            "status",
            _enum(["open", "review_required", "approved", "locked"], "period_status", 24),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("month IS NULL OR (month >= 1 AND month <= 12)", name=op.f("ck_reporting_periods_valid_month")),
        sa.CheckConstraint("start_date <= end_date", name=op.f("ck_reporting_periods_valid_date_range")),
        sa.CheckConstraint("version >= 1", name=op.f("ck_reporting_periods_version_positive")),
        sa.ForeignKeyConstraint(
            ["facility_id"],
            ["facilities.id"],
            name=op.f("fk_reporting_periods_facility_id_facilities"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organisations.id"],
            name=op.f("fk_reporting_periods_org_id_organisations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reporting_periods")),
        sa.UniqueConstraint("org_id", "facility_id", "label", name="uq_periods_org_facility_label"),
    )
    op.create_index(op.f("ix_reporting_periods_facility_id"), "reporting_periods", ["facility_id"], unique=False)
    op.create_index(op.f("ix_reporting_periods_org_id"), "reporting_periods", ["org_id"], unique=False)

    op.create_table(
        "buyer_relationships",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("supplier_org_id", sa.String(length=36), nullable=False),
        sa.Column("buyer_org_id", sa.String(length=36), nullable=True),
        sa.Column("buyer_label", sa.String(length=200), nullable=False),
        sa.Column("contact_note", sa.Text(), nullable=True),
        sa.Column(
            "status",
            _enum(["pending", "approved", "revoked"], "buyer_relationship_status", 24),
            nullable=False,
        ),
        sa.Column("approved_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["approved_by_user_id"],
            ["users.id"],
            name=op.f("fk_buyer_relationships_approved_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["buyer_org_id"],
            ["organisations.id"],
            name=op.f("fk_buyer_relationships_buyer_org_id_organisations"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["supplier_org_id"],
            ["organisations.id"],
            name=op.f("fk_buyer_relationships_supplier_org_id_organisations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_buyer_relationships")),
    )
    op.create_index(op.f("ix_buyer_relationships_buyer_org_id"), "buyer_relationships", ["buyer_org_id"], unique=False)
    op.create_index(op.f("ix_buyer_relationships_supplier_org_id"), "buyer_relationships", ["supplier_org_id"], unique=False)

    op.create_table(
        "invitations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("email_hint", sa.String(length=255), nullable=True),
        sa.Column("role", _enum(["owner", "operator", "buyer_reviewer"], "invitation_role", 24), nullable=False),
        sa.Column("facility_ids_json", sa.JSON(), nullable=True),
        sa.Column("buyer_relationship_id", sa.String(length=36), nullable=True),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["accepted_by_user_id"],
            ["users.id"],
            name=op.f("fk_invitations_accepted_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["buyer_relationship_id"],
            ["buyer_relationships.id"],
            name=op.f("fk_invitations_buyer_relationship_id_buyer_relationships"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_invitations_created_by_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organisations.id"],
            name=op.f("fk_invitations_org_id_organisations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_invitations")),
    )
    op.create_index(op.f("ix_invitations_org_id"), "invitations", ["org_id"], unique=False)
    op.create_index(op.f("ix_invitations_token_hash"), "invitations", ["token_hash"], unique=True)

    op.create_table(
        "documents",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("facility_id", sa.String(length=36), nullable=False),
        sa.Column("period_id", sa.String(length=36), nullable=True),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("stored_filename", sa.String(length=255), nullable=False),
        sa.Column("mime_type", sa.String(length=120), nullable=False),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("sha256_hash", sa.String(length=64), nullable=False),
        sa.Column("storage_status", _enum(["stored", "deleted"], "document_storage_status", 16), nullable=False),
        sa.Column("retention_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "consent_mode",
            _enum(["local_only", "amd_only", "amd_with_gemini_fallback"], "document_consent_mode", 32),
            nullable=False,
        ),
        sa.Column("extraction_provider", sa.String(length=64), nullable=True),
        sa.Column("extraction_status", sa.String(length=64), nullable=False),
        sa.Column("extracted_text_redacted", sa.Text(), nullable=True),
        sa.Column("raw_extraction_json", sa.JSON(), nullable=True),
        sa.Column("uploaded_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["facility_id"],
            ["facilities.id"],
            name=op.f("fk_documents_facility_id_facilities"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organisations.id"],
            name=op.f("fk_documents_org_id_organisations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["period_id"],
            ["reporting_periods.id"],
            name=op.f("fk_documents_period_id_reporting_periods"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by_user_id"],
            ["users.id"],
            name=op.f("fk_documents_uploaded_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_documents")),
        sa.UniqueConstraint("stored_filename", name=op.f("uq_documents_stored_filename")),
    )
    op.create_index(op.f("ix_documents_facility_id"), "documents", ["facility_id"], unique=False)
    op.create_index(op.f("ix_documents_org_id"), "documents", ["org_id"], unique=False)
    op.create_index(op.f("ix_documents_period_id"), "documents", ["period_id"], unique=False)
    op.create_index(op.f("ix_documents_sha256_hash"), "documents", ["sha256_hash"], unique=False)

    op.create_table(
        "import_batches",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("facility_id", sa.String(length=36), nullable=False),
        sa.Column("period_id", sa.String(length=36), nullable=True),
        sa.Column(
            "source_type",
            _enum(["csv_ledger", "csv_stage", "tally_xml", "tally_csv", "document_extraction"], "import_source_type", 32),
            nullable=False,
        ),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("status", _enum(["preview", "committed", "failed"], "import_batch_status", 24), nullable=False),
        sa.Column("mapping_json", sa.JSON(), nullable=True),
        sa.Column("total_rows", sa.Integer(), nullable=False),
        sa.Column("imported_rows", sa.Integer(), nullable=False),
        sa.Column("duplicate_rows", sa.Integer(), nullable=False),
        sa.Column("conflict_rows", sa.Integer(), nullable=False),
        sa.Column("error_rows", sa.Integer(), nullable=False),
        sa.Column("errors_json", sa.JSON(), nullable=True),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("version >= 1", name=op.f("ck_import_batches_version_positive")),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_import_batches_created_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["facility_id"],
            ["facilities.id"],
            name=op.f("fk_import_batches_facility_id_facilities"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organisations.id"],
            name=op.f("fk_import_batches_org_id_organisations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["period_id"],
            ["reporting_periods.id"],
            name=op.f("fk_import_batches_period_id_reporting_periods"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_import_batches")),
    )
    op.create_index(op.f("ix_import_batches_facility_id"), "import_batches", ["facility_id"], unique=False)
    op.create_index(op.f("ix_import_batches_org_id"), "import_batches", ["org_id"], unique=False)
    op.create_index(op.f("ix_import_batches_period_id"), "import_batches", ["period_id"], unique=False)

    op.create_table(
        "activity_records",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("facility_id", sa.String(length=36), nullable=False),
        sa.Column("period_id", sa.String(length=36), nullable=False),
        sa.Column("import_batch_id", sa.String(length=36), nullable=True),
        sa.Column("document_id", sa.String(length=36), nullable=True),
        sa.Column(
            "record_kind",
            _enum(
                ["electricity", "fuel_purchase", "fuel_consumption", "material_purchase", "process_stage", "waste"],
                "record_kind",
                32,
            ),
            nullable=False,
        ),
        sa.Column("is_internal_id", sa.Boolean(), nullable=False),
        sa.Column("internal_ref", sa.String(length=120), nullable=True),
        sa.Column("issuer", sa.String(length=200), nullable=True),
        sa.Column("document_type", sa.String(length=80), nullable=True),
        sa.Column("document_number", sa.String(length=120), nullable=True),
        sa.Column("line_number", sa.Integer(), nullable=False),
        sa.Column("issue_date", sa.Date(), nullable=True),
        sa.Column("billing_period_start", sa.Date(), nullable=True),
        sa.Column("billing_period_end", sa.Date(), nullable=True),
        sa.Column("financial_year", sa.String(length=20), nullable=True),
        sa.Column("activity_name", sa.String(length=255), nullable=False),
        sa.Column("fuel_or_material_type", sa.String(length=160), nullable=True),
        sa.Column("quantity", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column("original_unit", sa.String(length=64), nullable=True),
        sa.Column("normalised_quantity", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column("normalised_unit", sa.String(length=64), nullable=True),
        sa.Column("amount_inr", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("voucher_type", _enum(["normal", "credit_note", "return"], "voucher_type", 24), nullable=True),
        sa.Column("source_excerpt", sa.Text(), nullable=True),
        sa.Column("source_page", sa.Integer(), nullable=True),
        sa.Column("source_note", sa.Text(), nullable=True),
        sa.Column("duplicate_key", sa.String(length=255), nullable=False),
        sa.Column(
            "duplicate_status",
            _enum(["unique", "exact_duplicate", "conflict", "near_duplicate", "excluded"], "duplicate_status", 24),
            nullable=False,
        ),
        sa.Column("duplicate_of_record_id", sa.String(length=36), nullable=True),
        sa.Column("linked_purchase_record_id", sa.String(length=36), nullable=True),
        sa.Column(
            "review_status",
            _enum(["draft", "needs_review", "approved", "excluded", "conflict"], "review_status", 24),
            nullable=False,
        ),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("approved_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("line_number >= 1", name=op.f("ck_activity_records_line_number_positive")),
        sa.CheckConstraint("revision >= 1", name=op.f("ck_activity_records_revision_positive")),
        sa.CheckConstraint("version >= 1", name=op.f("ck_activity_records_version_positive")),
        sa.ForeignKeyConstraint(
            ["approved_by_user_id"],
            ["users.id"],
            name=op.f("fk_activity_records_approved_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_activity_records_created_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_activity_records_document_id_documents"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["duplicate_of_record_id"],
            ["activity_records.id"],
            name=op.f("fk_activity_records_duplicate_of_record_id_activity_records"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["facility_id"],
            ["facilities.id"],
            name=op.f("fk_activity_records_facility_id_facilities"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["import_batch_id"],
            ["import_batches.id"],
            name=op.f("fk_activity_records_import_batch_id_import_batches"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["linked_purchase_record_id"],
            ["activity_records.id"],
            name=op.f("fk_activity_records_linked_purchase_record_id_activity_records"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organisations.id"],
            name=op.f("fk_activity_records_org_id_organisations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["period_id"],
            ["reporting_periods.id"],
            name=op.f("fk_activity_records_period_id_reporting_periods"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_activity_records")),
    )
    op.create_index(op.f("ix_activity_records_document_id"), "activity_records", ["document_id"], unique=False)
    op.create_index(op.f("ix_activity_records_duplicate_key"), "activity_records", ["duplicate_key"], unique=False)
    op.create_index(op.f("ix_activity_records_facility_id"), "activity_records", ["facility_id"], unique=False)
    op.create_index(op.f("ix_activity_records_import_batch_id"), "activity_records", ["import_batch_id"], unique=False)
    op.create_index(op.f("ix_activity_records_org_id"), "activity_records", ["org_id"], unique=False)
    op.create_index(op.f("ix_activity_records_period_id"), "activity_records", ["period_id"], unique=False)
    op.create_index("ix_activity_records_org_dup_key", "activity_records", ["org_id", "duplicate_key"], unique=False)
    op.create_index("ix_activity_records_org_dup_status", "activity_records", ["org_id", "duplicate_status"], unique=False)
    op.create_index("ix_activity_records_org_review_status", "activity_records", ["org_id", "review_status"], unique=False)
    op.create_index("ix_activity_records_scope", "activity_records", ["org_id", "facility_id", "period_id"], unique=False)

    op.create_table(
        "activity_revisions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("record_id", sa.String(length=36), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("previous_snapshot_json", sa.JSON(), nullable=True),
        sa.Column("new_snapshot_json", sa.JSON(), nullable=False),
        sa.Column("change_reason", sa.Text(), nullable=True),
        sa.Column("changed_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["changed_by_user_id"],
            ["users.id"],
            name=op.f("fk_activity_revisions_changed_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["record_id"],
            ["activity_records.id"],
            name=op.f("fk_activity_revisions_record_id_activity_records"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_activity_revisions")),
        sa.UniqueConstraint("record_id", "revision", name="uq_activity_revisions_rec_rev"),
    )
    op.create_index(op.f("ix_activity_revisions_record_id"), "activity_revisions", ["record_id"], unique=False)

    op.create_table(
        "factor_versions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=True),
        sa.Column("code", sa.String(length=120), nullable=False),
        sa.Column("activity", sa.String(length=160), nullable=False),
        sa.Column("scope", sa.String(length=1), nullable=False),
        sa.Column("category", sa.String(length=120), nullable=False),
        sa.Column("geography", sa.String(length=120), nullable=False),
        sa.Column("unit", sa.String(length=64), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("value", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("ghg_basis", sa.String(length=64), nullable=False),
        sa.Column("publication", sa.String(length=255), nullable=False),
        sa.Column("source_citation", sa.Text(), nullable=False),
        sa.Column("source_url", sa.String(length=500), nullable=True),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("version_tag", sa.String(length=80), nullable=False),
        sa.Column("is_illustrative", sa.Boolean(), nullable=False),
        sa.Column("review_status", _enum(["draft", "approved", "retired"], "factor_review_status", 16), nullable=False),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("scope IN ('1', '2', '3')", name=op.f("ck_factor_versions_valid_scope")),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_factor_versions_created_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organisations.id"],
            name=op.f("fk_factor_versions_org_id_organisations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_factor_versions")),
    )
    op.create_index(op.f("ix_factor_versions_code"), "factor_versions", ["code"], unique=False)
    op.create_index("ix_factor_versions_lookup", "factor_versions", ["org_id", "code", "version_tag"], unique=False)
    op.create_index(op.f("ix_factor_versions_org_id"), "factor_versions", ["org_id"], unique=False)
    op.create_index(op.f("ix_factor_versions_version_tag"), "factor_versions", ["version_tag"], unique=False)

    op.create_table(
        "calculation_snapshots",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("facility_id", sa.String(length=36), nullable=False),
        sa.Column("period_id", sa.String(length=36), nullable=False),
        sa.Column("scope1_tco2e", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("scope2_tco2e", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("scope3_tco2e", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("total_tco2e", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("excluded_tco2e", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("intensity_per_unit", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column("production_unit", sa.String(length=64), nullable=True),
        sa.Column("is_partial", sa.Boolean(), nullable=False),
        sa.Column("unresolved_count", sa.Integer(), nullable=False),
        sa.Column("conflict_count", sa.Integer(), nullable=False),
        sa.Column("duplicate_count", sa.Integer(), nullable=False),
        sa.Column("missing_factor_items_json", sa.JSON(), nullable=False),
        sa.Column("factor_versions_used_json", sa.JSON(), nullable=False),
        sa.Column("breakdown_json", sa.JSON(), nullable=False),
        sa.Column("inclusions_json", sa.JSON(), nullable=False),
        sa.Column("exclusions_json", sa.JSON(), nullable=False),
        sa.Column("methodology_note", sa.Text(), nullable=False),
        sa.Column("is_demo", sa.Boolean(), nullable=False),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("triggered_by_user_id", sa.String(length=36), nullable=True),
        sa.ForeignKeyConstraint(
            ["facility_id"],
            ["facilities.id"],
            name=op.f("fk_calculation_snapshots_facility_id_facilities"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organisations.id"],
            name=op.f("fk_calculation_snapshots_org_id_organisations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["period_id"],
            ["reporting_periods.id"],
            name=op.f("fk_calculation_snapshots_period_id_reporting_periods"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["triggered_by_user_id"],
            ["users.id"],
            name=op.f("fk_calculation_snapshots_triggered_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_calculation_snapshots")),
    )
    op.create_index("ix_calc_snapshots_scope_time", "calculation_snapshots", ["org_id", "facility_id", "period_id", "computed_at"], unique=False)
    op.create_index(op.f("ix_calculation_snapshots_facility_id"), "calculation_snapshots", ["facility_id"], unique=False)
    op.create_index(op.f("ix_calculation_snapshots_org_id"), "calculation_snapshots", ["org_id"], unique=False)
    op.create_index(op.f("ix_calculation_snapshots_period_id"), "calculation_snapshots", ["period_id"], unique=False)

    op.create_table(
        "upgrade_options",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("facility_id", sa.String(length=36), nullable=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column(
            "category",
            _enum(["motor_controls", "led_retrofit", "compressor_upgrade", "custom"], "upgrade_category", 32),
            nullable=False,
        ),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("upfront_cost_inr", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("annual_extra_cost_inr", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("monthly_kwh_saved", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column("monthly_savings_json", sa.JSON(), nullable=True),
        sa.Column("tariff_inr_per_kwh", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column("lifetime_years", sa.Integer(), nullable=False),
        sa.Column("discount_rate", sa.Numeric(precision=8, scale=6), nullable=False),
        sa.Column("evidence_source", sa.String(length=255), nullable=True),
        sa.Column("depends_on_json", sa.JSON(), nullable=True),
        sa.Column("mutually_exclusive_group", sa.String(length=120), nullable=True),
        sa.Column("overlap_group", sa.String(length=120), nullable=True),
        sa.Column("is_private", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("is_demo", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("lifetime_years >= 1", name=op.f("ck_upgrade_options_lifetime_positive")),
        sa.CheckConstraint("version >= 1", name=op.f("ck_upgrade_options_version_positive")),
        sa.ForeignKeyConstraint(
            ["facility_id"],
            ["facilities.id"],
            name=op.f("fk_upgrade_options_facility_id_facilities"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organisations.id"],
            name=op.f("fk_upgrade_options_org_id_organisations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_upgrade_options")),
    )
    op.create_index(op.f("ix_upgrade_options_facility_id"), "upgrade_options", ["facility_id"], unique=False)
    op.create_index(op.f("ix_upgrade_options_org_id"), "upgrade_options", ["org_id"], unique=False)

    op.create_table(
        "scenarios",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("facility_id", sa.String(length=36), nullable=True),
        sa.Column("period_id", sa.String(length=36), nullable=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("budget_inr", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("tariff_inr_per_kwh", sa.Numeric(precision=18, scale=4), nullable=False),
        sa.Column(
            "objective",
            _enum(
                ["shortest_payback", "max_net_savings", "max_avoided_emissions", "max_npv"],
                "scenario_objective",
                32,
            ),
            nullable=False,
        ),
        sa.Column("selected_option_ids_json", sa.JSON(), nullable=False),
        sa.Column("params_json", sa.JSON(), nullable=False),
        sa.Column("result_summary_json", sa.JSON(), nullable=False),
        sa.Column("is_projected", sa.Boolean(), nullable=False),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("version >= 1", name=op.f("ck_scenarios_version_positive")),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_scenarios_created_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["facility_id"],
            ["facilities.id"],
            name=op.f("fk_scenarios_facility_id_facilities"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organisations.id"],
            name=op.f("fk_scenarios_org_id_organisations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["period_id"],
            ["reporting_periods.id"],
            name=op.f("fk_scenarios_period_id_reporting_periods"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_scenarios")),
    )
    op.create_index(op.f("ix_scenarios_facility_id"), "scenarios", ["facility_id"], unique=False)
    op.create_index(op.f("ix_scenarios_org_id"), "scenarios", ["org_id"], unique=False)

    op.create_table(
        "implementation_items",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("facility_id", sa.String(length=36), nullable=False),
        sa.Column("upgrade_option_id", sa.String(length=36), nullable=True),
        sa.Column("scenario_id", sa.String(length=36), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column(
            "status",
            _enum(["planned", "in_progress", "completed", "paused"], "implementation_status", 24),
            nullable=False,
        ),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("expected_monthly_kwh_saved", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column("expected_annual_savings_inr", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("actual_readings_json", sa.JSON(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("version >= 1", name=op.f("ck_implementation_items_version_positive")),
        sa.ForeignKeyConstraint(
            ["facility_id"],
            ["facilities.id"],
            name=op.f("fk_implementation_items_facility_id_facilities"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organisations.id"],
            name=op.f("fk_implementation_items_org_id_organisations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["scenario_id"],
            ["scenarios.id"],
            name=op.f("fk_implementation_items_scenario_id_scenarios"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["upgrade_option_id"],
            ["upgrade_options.id"],
            name=op.f("fk_implementation_items_upgrade_option_id_upgrade_options"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_implementation_items")),
    )
    op.create_index(op.f("ix_implementation_items_facility_id"), "implementation_items", ["facility_id"], unique=False)
    op.create_index(op.f("ix_implementation_items_org_id"), "implementation_items", ["org_id"], unique=False)

    op.create_table(
        "reports",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("facility_id", sa.String(length=36), nullable=False),
        sa.Column("period_id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("report_type", _enum(["buyer_report", "internal_report"], "report_type", 24), nullable=False),
        sa.Column(
            "status",
            _enum(
                ["draft", "review_required", "ready_for_approval", "approved", "shared", "withdrawn", "superseded"],
                "report_status",
                24,
            ),
            nullable=False,
        ),
        sa.Column("current_revision", sa.Integer(), nullable=False),
        sa.Column("calculation_snapshot_id", sa.String(length=36), nullable=True),
        sa.Column("boundary_note", sa.Text(), nullable=True),
        sa.Column("superseded_by_report_id", sa.String(length=36), nullable=True),
        sa.Column("approved_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("shared_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("current_revision >= 1", name=op.f("ck_reports_current_revision_positive")),
        sa.CheckConstraint("version >= 1", name=op.f("ck_reports_version_positive")),
        sa.ForeignKeyConstraint(
            ["approved_by_user_id"],
            ["users.id"],
            name=op.f("fk_reports_approved_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["calculation_snapshot_id"],
            ["calculation_snapshots.id"],
            name=op.f("fk_reports_calculation_snapshot_id_calculation_snapshots"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["facility_id"],
            ["facilities.id"],
            name=op.f("fk_reports_facility_id_facilities"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organisations.id"],
            name=op.f("fk_reports_org_id_organisations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["period_id"],
            ["reporting_periods.id"],
            name=op.f("fk_reports_period_id_reporting_periods"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["superseded_by_report_id"],
            ["reports.id"],
            name=op.f("fk_reports_superseded_by_report_id_reports"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reports")),
    )
    op.create_index(op.f("ix_reports_facility_id"), "reports", ["facility_id"], unique=False)
    op.create_index(op.f("ix_reports_org_id"), "reports", ["org_id"], unique=False)
    op.create_index(op.f("ix_reports_period_id"), "reports", ["period_id"], unique=False)
    op.create_index(op.f("ix_reports_status"), "reports", ["status"], unique=False)

    op.create_table(
        "report_revisions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("report_id", sa.String(length=36), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("status_at_snapshot", sa.String(length=40), nullable=False),
        sa.Column("allowlisted_payload_json", sa.JSON(), nullable=False),
        sa.Column("internal_payload_json", sa.JSON(), nullable=True),
        sa.Column("calculation_snapshot_id", sa.String(length=36), nullable=True),
        sa.Column("factor_versions_json", sa.JSON(), nullable=False),
        sa.Column("approval_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("invalidated_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["approved_by_user_id"],
            ["users.id"],
            name=op.f("fk_report_revisions_approved_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["calculation_snapshot_id"],
            ["calculation_snapshots.id"],
            name=op.f("fk_report_revisions_calculation_snapshot_id_calculation_snapshots"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["report_id"],
            ["reports.id"],
            name=op.f("fk_report_revisions_report_id_reports"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_report_revisions")),
        sa.UniqueConstraint("report_id", "revision", name="uq_report_revisions_rep_rev"),
    )
    op.create_index(op.f("ix_report_revisions_report_id"), "report_revisions", ["report_id"], unique=False)

    op.create_table(
        "access_grants",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("report_id", sa.String(length=36), nullable=False),
        sa.Column("report_revision", sa.Integer(), nullable=False),
        sa.Column("supplier_org_id", sa.String(length=36), nullable=False),
        sa.Column("buyer_org_id", sa.String(length=36), nullable=True),
        sa.Column("buyer_relationship_id", sa.String(length=36), nullable=True),
        sa.Column("buyer_user_id", sa.String(length=36), nullable=True),
        sa.Column("granted_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("granted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by_user_id", sa.String(length=36), nullable=True),
        sa.ForeignKeyConstraint(
            ["buyer_org_id"],
            ["organisations.id"],
            name=op.f("fk_access_grants_buyer_org_id_organisations"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["buyer_relationship_id"],
            ["buyer_relationships.id"],
            name=op.f("fk_access_grants_buyer_relationship_id_buyer_relationships"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["buyer_user_id"],
            ["users.id"],
            name=op.f("fk_access_grants_buyer_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["granted_by_user_id"],
            ["users.id"],
            name=op.f("fk_access_grants_granted_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["report_id"],
            ["reports.id"],
            name=op.f("fk_access_grants_report_id_reports"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["revoked_by_user_id"],
            ["users.id"],
            name=op.f("fk_access_grants_revoked_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["supplier_org_id"],
            ["organisations.id"],
            name=op.f("fk_access_grants_supplier_org_id_organisations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_access_grants")),
    )
    op.create_index(op.f("ix_access_grants_buyer_org_id"), "access_grants", ["buyer_org_id"], unique=False)
    op.create_index(op.f("ix_access_grants_buyer_user_id"), "access_grants", ["buyer_user_id"], unique=False)
    op.create_index("ix_access_grants_report_buyer", "access_grants", ["report_id", "buyer_user_id", "buyer_org_id"], unique=False)
    op.create_index(op.f("ix_access_grants_report_id"), "access_grants", ["report_id"], unique=False)
    op.create_index(op.f("ix_access_grants_supplier_org_id"), "access_grants", ["supplier_org_id"], unique=False)

    op.create_table(
        "clarification_threads",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("report_id", sa.String(length=36), nullable=False),
        sa.Column("supplier_org_id", sa.String(length=36), nullable=False),
        sa.Column("buyer_org_id", sa.String(length=36), nullable=True),
        sa.Column("subject", sa.String(length=255), nullable=False),
        sa.Column("status", _enum(["open", "answered", "closed"], "clarification_status", 16), nullable=False),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["buyer_org_id"],
            ["organisations.id"],
            name=op.f("fk_clarification_threads_buyer_org_id_organisations"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_clarification_threads_created_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["report_id"],
            ["reports.id"],
            name=op.f("fk_clarification_threads_report_id_reports"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["supplier_org_id"],
            ["organisations.id"],
            name=op.f("fk_clarification_threads_supplier_org_id_organisations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_clarification_threads")),
    )
    op.create_index(op.f("ix_clarification_threads_report_id"), "clarification_threads", ["report_id"], unique=False)
    op.create_index(op.f("ix_clarification_threads_supplier_org_id"), "clarification_threads", ["supplier_org_id"], unique=False)

    op.create_table(
        "clarification_messages",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("thread_id", sa.String(length=36), nullable=False),
        sa.Column("sender_user_id", sa.String(length=36), nullable=False),
        sa.Column("sender_role", sa.String(length=40), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["sender_user_id"],
            ["users.id"],
            name=op.f("fk_clarification_messages_sender_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["thread_id"],
            ["clarification_threads.id"],
            name=op.f("fk_clarification_messages_thread_id_clarification_threads"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_clarification_messages")),
    )
    op.create_index(op.f("ix_clarification_messages_thread_id"), "clarification_messages", ["thread_id"], unique=False)

    op.create_table(
        "tally_mappings",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("package_type", _enum(["tallyprime", "other_csv"], "tally_package_type", 24), nullable=False),
        sa.Column("mapping_json", sa.JSON(), nullable=False),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_tally_mappings_created_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organisations.id"],
            name=op.f("fk_tally_mappings_org_id_organisations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tally_mappings")),
        sa.UniqueConstraint("org_id", "name", name="uq_tally_mappings_org_name"),
    )
    op.create_index(op.f("ix_tally_mappings_org_id"), "tally_mappings", ["org_id"], unique=False)

    op.create_table(
        "pilot_metrics",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=False),
        sa.Column("facility_id", sa.String(length=36), nullable=True),
        sa.Column("period_id", sa.String(length=36), nullable=True),
        sa.Column("preparation_minutes", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("unresolved_differences_count", sa.Integer(), nullable=True),
        sa.Column("buyer_followup_questions_count", sa.Integer(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("recorded_by_user_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["facility_id"],
            ["facilities.id"],
            name=op.f("fk_pilot_metrics_facility_id_facilities"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organisations.id"],
            name=op.f("fk_pilot_metrics_org_id_organisations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["period_id"],
            ["reporting_periods.id"],
            name=op.f("fk_pilot_metrics_period_id_reporting_periods"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["recorded_by_user_id"],
            ["users.id"],
            name=op.f("fk_pilot_metrics_recorded_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pilot_metrics")),
    )
    op.create_index(op.f("ix_pilot_metrics_org_id"), "pilot_metrics", ["org_id"], unique=False)

    op.create_table(
        "audit_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("org_id", sa.String(length=36), nullable=True),
        sa.Column("facility_id", sa.String(length=36), nullable=True),
        sa.Column("actor_user_id", sa.String(length=36), nullable=True),
        sa.Column("action", sa.String(length=120), nullable=False),
        sa.Column("entity_type", sa.String(length=80), nullable=False),
        sa.Column("entity_id", sa.String(length=64), nullable=True),
        sa.Column("summary_safe", sa.Text(), nullable=False),
        sa.Column("metadata_safe_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name=op.f("fk_audit_events_actor_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["facility_id"],
            ["facilities.id"],
            name=op.f("fk_audit_events_facility_id_facilities"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organisations.id"],
            name=op.f("fk_audit_events_org_id_organisations"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_events")),
    )
    op.create_index(op.f("ix_audit_events_action"), "audit_events", ["action"], unique=False)
    op.create_index(op.f("ix_audit_events_created_at"), "audit_events", ["created_at"], unique=False)
    op.create_index(op.f("ix_audit_events_entity_type"), "audit_events", ["entity_type"], unique=False)
    op.create_index(op.f("ix_audit_events_org_id"), "audit_events", ["org_id"], unique=False)


def downgrade() -> None:
    op.drop_table("audit_events")
    op.drop_table("pilot_metrics")
    op.drop_table("tally_mappings")
    op.drop_table("clarification_messages")
    op.drop_table("clarification_threads")
    op.drop_table("access_grants")
    op.drop_table("report_revisions")
    op.drop_table("reports")
    op.drop_table("implementation_items")
    op.drop_table("scenarios")
    op.drop_table("upgrade_options")
    op.drop_table("calculation_snapshots")
    op.drop_table("factor_versions")
    op.drop_table("activity_revisions")
    op.drop_table("activity_records")
    op.drop_table("import_batches")
    op.drop_table("documents")
    op.drop_table("invitations")
    op.drop_table("buyer_relationships")
    op.drop_table("reporting_periods")
    op.drop_table("memberships")
    op.drop_table("sessions")
    op.drop_table("facilities")
    op.drop_table("organisations")
    op.drop_table("users")
