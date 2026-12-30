"""SQLAlchemy 2 declarative models for CarbonKhata.

Uses portable types (String(36) UUID keys, JSON, Numeric(18, 6/4/2), and non-native
CHECK-constrained enums) so schemas behave identically on SQLite dev and PostgreSQL.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum as SQLEnum,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    false as sa_false,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base, TimestampMixin, new_uuid, utc_now


def _enum_col(enum_cls: type[Enum], name: str, length: int = 40) -> SQLEnum:
    return SQLEnum(
        enum_cls,
        values_callable=lambda cls: [member.value for member in cls],
        native_enum=False,
        create_constraint=True,
        validate_strings=True,
        name=name,
        length=length,
    )


class _StrValueEnum(str, Enum):
    """String enum whose ``str()`` returns the wire value in Python 3.11+."""

    def __str__(self) -> str:
        return self.value


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------


class PreferredLanguage(_StrValueEnum):
    EN = "en"
    HI = "hi"


class MemberRole(_StrValueEnum):
    OWNER = "owner"
    OPERATOR = "operator"
    BUYER_REVIEWER = "buyer_reviewer"


class MembershipStatus(_StrValueEnum):
    ACTIVE = "active"
    INVITED = "invited"
    SUSPENDED = "suspended"
    REVOKED = "revoked"


class PeriodStatus(_StrValueEnum):
    OPEN = "open"
    REVIEW_REQUIRED = "review_required"
    APPROVED = "approved"
    LOCKED = "locked"


class BuyerRelationshipStatus(_StrValueEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REVOKED = "revoked"


class DocumentStorageStatus(_StrValueEnum):
    STORED = "stored"
    DELETED = "deleted"


class ConsentMode(_StrValueEnum):
    LOCAL_ONLY = "local_only"
    AMD_ONLY = "amd_only"
    AMD_WITH_GEMINI_FALLBACK = "amd_with_gemini_fallback"


class ImportSourceType(_StrValueEnum):
    CSV_LEDGER = "csv_ledger"
    CSV_STAGE = "csv_stage"
    TALLY_XML = "tally_xml"
    TALLY_CSV = "tally_csv"
    DOCUMENT_EXTRACTION = "document_extraction"


class ImportBatchStatus(_StrValueEnum):
    PREVIEW = "preview"
    COMMITTED = "committed"
    FAILED = "failed"


class RecordKind(_StrValueEnum):
    ELECTRICITY = "electricity"
    FUEL_PURCHASE = "fuel_purchase"
    FUEL_CONSUMPTION = "fuel_consumption"
    MATERIAL_PURCHASE = "material_purchase"
    PROCESS_STAGE = "process_stage"
    WASTE = "waste"


class VoucherType(_StrValueEnum):
    NORMAL = "normal"
    CREDIT_NOTE = "credit_note"
    RETURN = "return"


class DuplicateStatus(_StrValueEnum):
    UNIQUE = "unique"
    EXACT_DUPLICATE = "exact_duplicate"
    CONFLICT = "conflict"
    NEAR_DUPLICATE = "near_duplicate"
    EXCLUDED = "excluded"


class ReviewStatus(_StrValueEnum):
    DRAFT = "draft"
    NEEDS_REVIEW = "needs_review"
    APPROVED = "approved"
    EXCLUDED = "excluded"
    CONFLICT = "conflict"


class FactorReviewStatus(_StrValueEnum):
    DRAFT = "draft"
    APPROVED = "approved"
    RETIRED = "retired"


class UpgradeCategory(_StrValueEnum):
    MOTOR_CONTROLS = "motor_controls"
    LED_RETROFIT = "led_retrofit"
    COMPRESSOR_UPGRADE = "compressor_upgrade"
    CUSTOM = "custom"


class ScenarioObjective(_StrValueEnum):
    SHORTEST_PAYBACK = "shortest_payback"
    MAX_NET_SAVINGS = "max_net_savings"
    MAX_AVOIDED_EMISSIONS = "max_avoided_emissions"
    MAX_NPV = "max_npv"
    MIN_INVESTMENT_FOR_TARGET = "min_investment_for_target"
    BALANCED_COST_CARBON = "balanced_cost_carbon"


class EntryMethod(_StrValueEnum):
    MANUAL = "manual"
    VOICE_LOCAL = "voice_local"
    DOCUMENT_EXTRACTION = "document_extraction"
    CSV_LEDGER = "csv_ledger"
    CSV_STAGE = "csv_stage"
    TALLY_XML = "tally_xml"
    TALLY_CSV = "tally_csv"


class EstimationStatus(_StrValueEnum):
    MEASURED = "measured"
    ESTIMATED = "estimated"
    SUPPLIER_REPORTED = "supplier_reported"
    UNKNOWN = "unknown"


class FactorVerificationState(_StrValueEnum):
    VERIFIED_PRIMARY = "verified_primary"
    REFERENCE_UNVERIFIED = "reference_unverified"
    ILLUSTRATIVE = "illustrative"
    SUPPLIER_EPD = "supplier_epd"
    ORG_CUSTOM = "org_custom"
    UNVERIFIED = "unverified"


class AnomalySeverity(_StrValueEnum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class AnomalyReviewStatus(_StrValueEnum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"


class ImplementationStatus(_StrValueEnum):
    PLANNED = "planned"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    PAUSED = "paused"
    RECOMMENDED = "recommended"
    SHORTLISTED = "shortlisted"
    APPROVED = "approved"
    SCHEDULED = "scheduled"
    IMPLEMENTED = "implemented"
    MONITORING = "monitoring"
    EVALUATED = "evaluated"
    CLOSED = "closed"


class VerificationTier(_StrValueEnum):
    SELF_REPORTED = "self_reported"
    ESTIMATED = "estimated"
    INDEPENDENTLY_VERIFIED = "independently_verified"


class TargetMetric(_StrValueEnum):
    ABSOLUTE_TCO2E = "absolute_tco2e"
    INTENSITY_KG_PER_UNIT = "intensity_kg_per_unit"


class TargetStatus(_StrValueEnum):
    DRAFT = "draft"
    PROPOSED = "proposed"
    ACCEPTED = "accepted"
    COUNTER_PROPOSED = "counter_proposed"
    REJECTED = "rejected"
    IN_PROGRESS = "in_progress"
    ACHIEVED = "achieved"
    EXPIRED = "expired"
    WITHDRAWN = "withdrawn"


class PassportStatus(_StrValueEnum):
    ACTIVE = "active"
    REVOKED = "revoked"
    SUPERSEDED = "superseded"
    EXPIRED = "expired"
    WITHDRAWN = "withdrawn"
    INVALIDATED = "invalidated"


class ReportType(_StrValueEnum):
    BUYER_REPORT = "buyer_report"
    INTERNAL_REPORT = "internal_report"


class ReportStatus(_StrValueEnum):
    DRAFT = "draft"
    REVIEW_REQUIRED = "review_required"
    READY_FOR_APPROVAL = "ready_for_approval"
    APPROVED = "approved"
    SHARED = "shared"
    WITHDRAWN = "withdrawn"
    SUPERSEDED = "superseded"


class ClarificationStatus(_StrValueEnum):
    OPEN = "open"
    ANSWERED = "answered"
    CLOSED = "closed"


class TallyPackageType(_StrValueEnum):
    TALLYPRIME = "tallyprime"
    OTHER_CSV = "other_csv"


# ---------------------------------------------------------------------------
# Identity, Organisations & Access
# ---------------------------------------------------------------------------


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    preferred_language: Mapped[str] = mapped_column(
        _enum_col(PreferredLanguage, "preferred_language", 8),
        default=PreferredLanguage.EN.value,
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    sessions: Mapped[list["Session"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
    memberships: Mapped[list["Membership"]] = relationship(
        back_populates="user",
        foreign_keys="Membership.user_id",
        cascade="all, delete-orphan",
    )


class Organisation(TimestampMixin, Base):
    __tablename__ = "organisations"
    __table_args__ = (CheckConstraint("version >= 1", name="version_positive"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    industry: Mapped[str | None] = mapped_column(String(160), nullable=True)
    state: Mapped[str | None] = mapped_column(String(120), nullable=True)
    currency: Mapped[str] = mapped_column(String(8), default="INR", nullable=False)
    electricity_tariff_inr: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    available_budget_inr: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    is_demo_sandbox: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    demo_owner_user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    onboarding_completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    memberships: Mapped[list["Membership"]] = relationship(
        back_populates="organisation",
        cascade="all, delete-orphan",
    )
    facilities: Mapped[list["Facility"]] = relationship(
        back_populates="organisation",
        cascade="all, delete-orphan",
    )


class Facility(TimestampMixin, Base):
    __tablename__ = "facilities"
    __table_args__ = (
        UniqueConstraint("org_id", "name", name="uq_facilities_org_name"),
        UniqueConstraint("org_id", "code", name="uq_facilities_org_code"),
        CheckConstraint("version >= 1", name="version_positive"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    state: Mapped[str | None] = mapped_column(String(120), nullable=True)
    industry: Mapped[str | None] = mapped_column(String(160), nullable=True)
    grid_region: Mapped[str | None] = mapped_column(String(120), nullable=True)
    expected_evidence_json: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(
        JSON,
        nullable=True,
    )
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    organisation: Mapped["Organisation"] = relationship(back_populates="facilities")
    periods: Mapped[list["ReportingPeriod"]] = relationship(
        back_populates="facility",
        cascade="all, delete-orphan",
    )


class Session(TimestampMixin, Base):
    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    active_org_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("organisations.id", ondelete="SET NULL"),
        nullable=True,
    )
    active_facility_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("facilities.id", ondelete="SET NULL"),
        nullable=True,
    )
    csrf_token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship(back_populates="sessions")


class Membership(TimestampMixin, Base):
    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("org_id", "user_id", name="uq_memberships_org_user"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[str] = mapped_column(
        _enum_col(MemberRole, "member_role", 24),
        nullable=False,
    )
    # None = all facilities (valid for owner); list[str] = restricted facility IDs (operator); buyer uses AccessGrant.
    facility_scope_json: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(
        _enum_col(MembershipStatus, "membership_status", 24),
        default=MembershipStatus.ACTIVE.value,
        nullable=False,
    )
    invited_by_user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    organisation: Mapped["Organisation"] = relationship(back_populates="memberships")
    user: Mapped["User"] = relationship(back_populates="memberships", foreign_keys=[user_id])


class ReportingPeriod(TimestampMixin, Base):
    __tablename__ = "reporting_periods"
    __table_args__ = (
        UniqueConstraint("org_id", "facility_id", "label", name="uq_periods_org_facility_label"),
        CheckConstraint("start_date <= end_date", name="valid_date_range"),
        CheckConstraint("month IS NULL OR (month >= 1 AND month <= 12)", name="valid_month"),
        CheckConstraint("version >= 1", name="version_positive"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    facility_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("facilities.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    label: Mapped[str] = mapped_column(String(100), nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    month: Mapped[int | None] = mapped_column(Integer, nullable=True)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    production_quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    production_unit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    electricity_tariff_inr: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    revenue_inr: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    boundary_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    product_mix_note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    expected_evidence_json: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(
        JSON,
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        _enum_col(PeriodStatus, "period_status", 24),
        default=PeriodStatus.OPEN.value,
        nullable=False,
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    facility: Mapped["Facility"] = relationship(back_populates="periods")


class BuyerRelationship(TimestampMixin, Base):
    __tablename__ = "buyer_relationships"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    supplier_org_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    buyer_org_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("organisations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    buyer_label: Mapped[str] = mapped_column(String(200), nullable=False)
    contact_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        _enum_col(BuyerRelationshipStatus, "buyer_relationship_status", 24),
        default=BuyerRelationshipStatus.PENDING.value,
        nullable=False,
    )
    approved_by_user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Invitation(TimestampMixin, Base):
    __tablename__ = "invitations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    email_hint: Mapped[str | None] = mapped_column(String(255), nullable=True)
    role: Mapped[str] = mapped_column(
        _enum_col(MemberRole, "invitation_role", 24),
        nullable=False,
    )
    facility_ids_json: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    buyer_relationship_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("buyer_relationships.id", ondelete="SET NULL"),
        nullable=True,
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    accepted_by_user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )


# ---------------------------------------------------------------------------
# Documents, Imports & Activity Ledger
# ---------------------------------------------------------------------------


class Document(TimestampMixin, Base):
    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    facility_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("facilities.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    period_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("reporting_periods.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    storage_status: Mapped[str] = mapped_column(
        _enum_col(DocumentStorageStatus, "document_storage_status", 16),
        default=DocumentStorageStatus.STORED.value,
        nullable=False,
    )
    retention_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    consent_mode: Mapped[str] = mapped_column(
        _enum_col(ConsentMode, "document_consent_mode", 32),
        default=ConsentMode.LOCAL_ONLY.value,
        nullable=False,
    )
    extraction_provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    extraction_status: Mapped[str] = mapped_column(String(64), default="uploaded", nullable=False)
    extracted_text_redacted: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_extraction_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    uploaded_by_user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ImportBatch(TimestampMixin, Base):
    __tablename__ = "import_batches"
    __table_args__ = (CheckConstraint("version >= 1", name="version_positive"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    facility_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("facilities.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    period_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("reporting_periods.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    source_type: Mapped[str] = mapped_column(
        _enum_col(ImportSourceType, "import_source_type", 32),
        nullable=False,
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(
        _enum_col(ImportBatchStatus, "import_batch_status", 24),
        default=ImportBatchStatus.PREVIEW.value,
        nullable=False,
    )
    mapping_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    total_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    imported_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duplicate_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    conflict_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    errors_json: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, nullable=True)
    created_by_user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class ActivityRecord(TimestampMixin, Base):
    __tablename__ = "activity_records"
    __table_args__ = (
        CheckConstraint("line_number >= 1", name="line_number_positive"),
        CheckConstraint("revision >= 1", name="revision_positive"),
        CheckConstraint("version >= 1", name="version_positive"),
        Index("ix_activity_records_scope", "org_id", "facility_id", "period_id"),
        Index("ix_activity_records_org_dup_key", "org_id", "duplicate_key"),
        Index("ix_activity_records_org_review_status", "org_id", "review_status"),
        Index("ix_activity_records_org_dup_status", "org_id", "duplicate_status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    facility_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("facilities.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    period_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("reporting_periods.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    import_batch_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("import_batches.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    document_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    record_kind: Mapped[str] = mapped_column(
        _enum_col(RecordKind, "record_kind", 32),
        nullable=False,
    )
    is_internal_id: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    internal_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    issuer: Mapped[str | None] = mapped_column(String(200), nullable=True)
    document_type: Mapped[str | None] = mapped_column(String(80), nullable=True)
    document_number: Mapped[str | None] = mapped_column(String(120), nullable=True)
    line_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    issue_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    billing_period_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    billing_period_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    financial_year: Mapped[str | None] = mapped_column(String(20), nullable=True)
    activity_name: Mapped[str] = mapped_column(String(255), nullable=False)
    fuel_or_material_type: Mapped[str | None] = mapped_column(String(160), nullable=True)
    # Explicit zero (0) is valid; NULL represents a missing/blank reading.
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    original_unit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    normalised_quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    normalised_unit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Financial amounts stay strictly separate from physical activity quantities.
    amount_inr: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    voucher_type: Mapped[str | None] = mapped_column(
        _enum_col(VoucherType, "voucher_type", 24),
        default=VoucherType.NORMAL.value,
        nullable=True,
    )
    source_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    entry_method: Mapped[str | None] = mapped_column(String(32), nullable=True)
    unit_conversion_note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    estimation_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    duplicate_key: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    duplicate_status: Mapped[str] = mapped_column(
        _enum_col(DuplicateStatus, "duplicate_status", 24),
        default=DuplicateStatus.UNIQUE.value,
        nullable=False,
    )
    duplicate_of_record_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("activity_records.id", ondelete="SET NULL"),
        nullable=True,
    )
    # Links fuel_consumption back to fuel_purchase so purchases are not double-counted.
    linked_purchase_record_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("activity_records.id", ondelete="SET NULL"),
        nullable=True,
    )
    review_status: Mapped[str] = mapped_column(
        _enum_col(ReviewStatus, "review_status", 24),
        default=ReviewStatus.DRAFT.value,
        nullable=False,
    )
    revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_by_user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    approved_by_user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    revisions: Mapped[list["ActivityRevision"]] = relationship(
        back_populates="record",
        cascade="all, delete-orphan",
    )


class ActivityRevision(Base):
    __tablename__ = "activity_revisions"
    __table_args__ = (UniqueConstraint("record_id", "revision", name="uq_activity_revisions_rec_rev"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    record_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("activity_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    previous_snapshot_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    new_snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    change_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    changed_by_user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    record: Mapped["ActivityRecord"] = relationship(back_populates="revisions")


# ---------------------------------------------------------------------------
# Emission Factors & Calculation Snapshots
# ---------------------------------------------------------------------------


class FactorVersion(TimestampMixin, Base):
    __tablename__ = "factor_versions"
    __table_args__ = (
        CheckConstraint("scope IN ('1', '2', '3')", name="valid_scope"),
        Index("ix_factor_versions_lookup", "org_id", "code", "version_tag"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    # NULL = global reference factor; non-NULL = org-scoped custom or Demo v1 factor.
    org_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    code: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    activity: Mapped[str] = mapped_column(String(160), nullable=False)
    scope: Mapped[str] = mapped_column(String(1), nullable=False)
    category: Mapped[str] = mapped_column(String(120), nullable=False)
    geography: Mapped[str] = mapped_column(String(120), nullable=False)
    unit: Mapped[str] = mapped_column(String(64), nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    value: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    ghg_basis: Mapped[str] = mapped_column(String(64), default="CO2e", nullable=False)
    publication: Mapped[str] = mapped_column(String(255), nullable=False)
    source_citation: Mapped[str] = mapped_column(Text, nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    version_tag: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    page_or_table: Mapped[str | None] = mapped_column(String(160), nullable=True)
    original_unit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    conversion_factor: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)
    conversion_note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    methodology: Mapped[str | None] = mapped_column(String(160), nullable=True)
    verification_state: Mapped[str | None] = mapped_column(String(40), nullable=True)
    biogenic_co2_memo_per_unit: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 6),
        nullable=True,
    )
    is_illustrative: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    review_status: Mapped[str] = mapped_column(
        _enum_col(FactorReviewStatus, "factor_review_status", 16),
        default=FactorReviewStatus.DRAFT.value,
        nullable=False,
    )
    created_by_user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class CalculationSnapshot(Base):
    __tablename__ = "calculation_snapshots"
    __table_args__ = (
        Index("ix_calc_snapshots_scope_time", "org_id", "facility_id", "period_id", "computed_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    facility_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("facilities.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    period_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("reporting_periods.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    scope1_tco2e: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    scope2_tco2e: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    scope3_tco2e: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    total_tco2e: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    excluded_tco2e: Mapped[Decimal] = mapped_column(Numeric(18, 6), default=Decimal("0"), nullable=False)
    intensity_per_unit: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    production_unit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_partial: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    unresolved_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    conflict_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duplicate_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    missing_factor_items_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    factor_versions_used_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    breakdown_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    inclusions_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    exclusions_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    methodology_note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    triggered_by_user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


# ---------------------------------------------------------------------------
# Investment Planning, Scenarios & Implementation Tracking
# ---------------------------------------------------------------------------


class UpgradeOption(TimestampMixin, Base):
    __tablename__ = "upgrade_options"
    __table_args__ = (
        CheckConstraint("lifetime_years >= 1", name="lifetime_positive"),
        CheckConstraint("version >= 1", name="version_positive"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    facility_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("facilities.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(
        _enum_col(UpgradeCategory, "upgrade_category", 32),
        default=UpgradeCategory.CUSTOM.value,
        nullable=False,
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # NULL represents unknown investment cost; explicit 0 represents zero upfront capex.
    upfront_cost_inr: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    annual_extra_cost_inr: Mapped[Decimal] = mapped_column(
        Numeric(18, 2),
        default=Decimal("0"),
        nullable=False,
    )
    monthly_kwh_saved: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    monthly_savings_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    tariff_inr_per_kwh: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    lifetime_years: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    discount_rate: Mapped[Decimal] = mapped_column(
        Numeric(8, 6),
        default=Decimal("0.10"),
        nullable=False,
    )
    evidence_source: Mapped[str | None] = mapped_column(String(255), nullable=True)
    depends_on_json: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    mutually_exclusive_group: Mapped[str | None] = mapped_column(String(120), nullable=True)
    overlap_group: Mapped[str | None] = mapped_column(String(120), nullable=True)
    action_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    is_zero_investment_candidate: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=sa_false(),
        nullable=False,
    )
    is_mandatory: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=sa_false(),
        nullable=False,
    )
    lead_time_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    deadline_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    downtime_hours: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    production_impact_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    risks_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    implementation_steps_json: Mapped[list[Any] | None] = mapped_column(JSON, nullable=True)
    required_inputs_json: Mapped[list[Any] | None] = mapped_column(JSON, nullable=True)
    verification_method: Mapped[str | None] = mapped_column(Text, nullable=True)
    resource_caps_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    compatibility_group: Mapped[str | None] = mapped_column(String(120), nullable=True)
    avoided_fuel_json: Mapped[dict[str, Any] | list[dict[str, Any]] | None] = mapped_column(
        JSON,
        nullable=True,
    )
    avoided_material_json: Mapped[dict[str, Any] | list[dict[str, Any]] | None] = mapped_column(
        JSON,
        nullable=True,
    )
    payback_ceiling_months: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    is_tariff_shift_only: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=sa_false(),
        nullable=False,
    )
    is_private: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Scenario(TimestampMixin, Base):
    __tablename__ = "scenarios"
    __table_args__ = (CheckConstraint("version >= 1", name="version_positive"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    facility_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("facilities.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    period_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("reporting_periods.id", ondelete="SET NULL"),
        nullable=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    budget_inr: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    tariff_inr_per_kwh: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    objective: Mapped[str] = mapped_column(
        _enum_col(ScenarioObjective, "scenario_objective", 32),
        default=ScenarioObjective.SHORTEST_PAYBACK.value,
        nullable=False,
    )
    selected_option_ids_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    params_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    result_summary_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    target_tco2e_reduction: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    baseline_snapshot_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("calculation_snapshots.id", ondelete="SET NULL"),
        nullable=True,
    )
    solver_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    is_globally_optimal: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    constraints_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    evidence_versions_json: Mapped[list[dict[str, Any]] | dict[str, Any] | None] = mapped_column(
        JSON,
        nullable=True,
    )
    is_projected: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by_user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class BuyerTarget(TimestampMixin, Base):
    __tablename__ = "buyer_targets"
    __table_args__ = (
        CheckConstraint("current_revision >= 1", name="current_revision_positive"),
        CheckConstraint("version >= 1", name="version_positive"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    supplier_org_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    buyer_org_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("organisations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    buyer_relationship_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("buyer_relationships.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    facility_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("facilities.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    baseline_period_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("reporting_periods.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    target_period_label: Mapped[str] = mapped_column(String(100), nullable=False)
    target_start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    target_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    scopes_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    metric: Mapped[str] = mapped_column(
        _enum_col(TargetMetric, "target_metric", 32),
        nullable=False,
    )
    reduction_pct: Mapped[Decimal] = mapped_column(Numeric(8, 4), nullable=False)
    deadline_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    measurement_method: Mapped[str | None] = mapped_column(String(255), nullable=True)
    production_requirement_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    expected_output_qty: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    expected_output_unit: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(
        _enum_col(TargetStatus, "target_status", 32),
        default=TargetStatus.DRAFT.value,
        nullable=False,
        index=True,
    )
    current_revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    proposed_by_role: Mapped[str] = mapped_column(String(24), nullable=False)
    proposed_by_user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    achieved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Supplier-approved buyer-visible counterproposal ONLY.
    shared_counter_projection_json: Mapped[dict[str, Any] | None] = mapped_column(
        JSON,
        nullable=True,
    )
    # Supplier-private plan — NEVER expose to buyer roles.
    supplier_private_plan_json: Mapped[dict[str, Any] | None] = mapped_column(
        JSON,
        nullable=True,
    )
    linked_scenario_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("scenarios.id", ondelete="SET NULL"),
        nullable=True,
    )
    linked_passport_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    revisions: Mapped[list["BuyerTargetRevision"]] = relationship(
        back_populates="target",
        cascade="all, delete-orphan",
    )


class BuyerTargetRevision(Base):
    __tablename__ = "buyer_target_revisions"
    __table_args__ = (
        UniqueConstraint("target_id", "revision", name="uq_buyer_target_revisions_target_rev"),
        CheckConstraint("revision >= 1", name="revision_positive"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    target_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("buyer_targets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    status_at_revision: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(24), nullable=False)
    actor_user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    buyer_visible_payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    supplier_private_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    change_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    target: Mapped["BuyerTarget"] = relationship(back_populates="revisions")


class FinancingScenario(TimestampMixin, Base):
    __tablename__ = "financing_scenarios"
    __table_args__ = (CheckConstraint("version >= 1", name="version_positive"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    facility_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("facilities.id", ondelete="SET NULL"),
        nullable=True,
    )
    upgrade_option_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("upgrade_options.id", ondelete="SET NULL"),
        nullable=True,
    )
    scheme_code: Mapped[str | None] = mapped_column(String(120), nullable=True)
    scheme_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    inputs_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    result_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_by_user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class ImplementationItem(TimestampMixin, Base):
    __tablename__ = "implementation_items"
    __table_args__ = (CheckConstraint("version >= 1", name="version_positive"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    facility_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("facilities.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    upgrade_option_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("upgrade_options.id", ondelete="SET NULL"),
        nullable=True,
    )
    scenario_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("scenarios.id", ondelete="SET NULL"),
        nullable=True,
    )
    target_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("buyer_targets.id", ondelete="SET NULL"),
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(
        _enum_col(ImplementationStatus, "implementation_status", 24),
        default=ImplementationStatus.PLANNED.value,
        nullable=False,
    )
    overlap_group: Mapped[str | None] = mapped_column(String(120), nullable=True)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    implemented_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    planned_upfront_cost_inr: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    actual_upfront_cost_inr: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    planned_annual_extra_cost_inr: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 2),
        nullable=True,
    )
    actual_annual_extra_cost_inr: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 2),
        nullable=True,
    )
    expected_monthly_kwh_saved: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    expected_annual_savings_inr: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    frozen_forecast_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    actual_readings_json: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, nullable=True)
    evidence_document_ids_json: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    verification_tier: Mapped[str | None] = mapped_column(
        _enum_col(VerificationTier, "verification_tier", 32),
        nullable=True,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    revisions: Mapped[list["ImplementationRevision"]] = relationship(
        back_populates="implementation",
        cascade="all, delete-orphan",
    )


class ImplementationRevision(Base):
    __tablename__ = "implementation_revisions"
    __table_args__ = (
        UniqueConstraint("implementation_id", "revision", name="uq_implementation_revisions_impl_rev"),
        CheckConstraint("revision >= 1", name="revision_positive"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    implementation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("implementation_items.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    status_at_revision: Mapped[str] = mapped_column(String(32), nullable=False)
    snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    change_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    changed_by_user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    implementation: Mapped["ImplementationItem"] = relationship(back_populates="revisions")


# ---------------------------------------------------------------------------
# Buyer Reports, Sharing Grants & Clarifications
# ---------------------------------------------------------------------------


class Report(TimestampMixin, Base):
    __tablename__ = "reports"
    __table_args__ = (
        CheckConstraint("current_revision >= 1", name="current_revision_positive"),
        CheckConstraint("version >= 1", name="version_positive"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    facility_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("facilities.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    period_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("reporting_periods.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    report_type: Mapped[str] = mapped_column(
        _enum_col(ReportType, "report_type", 24),
        default=ReportType.BUYER_REPORT.value,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        _enum_col(ReportStatus, "report_status", 24),
        default=ReportStatus.DRAFT.value,
        nullable=False,
        index=True,
    )
    current_revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    calculation_snapshot_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("calculation_snapshots.id", ondelete="SET NULL"),
        nullable=True,
    )
    boundary_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    superseded_by_report_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("reports.id", ondelete="SET NULL"),
        nullable=True,
    )
    approved_by_user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    shared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    revisions: Mapped[list["ReportRevision"]] = relationship(
        back_populates="report",
        cascade="all, delete-orphan",
    )


class ReportRevision(Base):
    __tablename__ = "report_revisions"
    __table_args__ = (UniqueConstraint("report_id", "revision", name="uq_report_revisions_rep_rev"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    report_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("reports.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    status_at_snapshot: Mapped[str] = mapped_column(String(40), nullable=False)
    # STRICT buyer allowlist payload — no invoice numbers, costs, tariffs, budgets, or private docs.
    allowlisted_payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    internal_payload_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    calculation_snapshot_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("calculation_snapshots.id", ondelete="SET NULL"),
        nullable=True,
    )
    factor_versions_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    approval_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by_user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    invalidated_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    report: Mapped["Report"] = relationship(back_populates="revisions")


class AccessGrant(Base):
    __tablename__ = "access_grants"
    __table_args__ = (
        Index("ix_access_grants_report_buyer", "report_id", "buyer_user_id", "buyer_org_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    report_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("reports.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    report_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    supplier_org_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    buyer_org_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("organisations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    buyer_relationship_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("buyer_relationships.id", ondelete="SET NULL"),
        nullable=True,
    )
    buyer_user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    granted_by_user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by_user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class ClarificationThread(TimestampMixin, Base):
    __tablename__ = "clarification_threads"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    report_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("reports.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    supplier_org_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    buyer_org_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("organisations.id", ondelete="SET NULL"),
        nullable=True,
    )
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(
        _enum_col(ClarificationStatus, "clarification_status", 16),
        default=ClarificationStatus.OPEN.value,
        nullable=False,
    )
    created_by_user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    messages: Mapped[list["ClarificationMessage"]] = relationship(
        back_populates="thread",
        cascade="all, delete-orphan",
    )


class ClarificationMessage(Base):
    __tablename__ = "clarification_messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    thread_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("clarification_threads.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sender_user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    sender_role: Mapped[str] = mapped_column(String(40), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    thread: Mapped["ClarificationThread"] = relationship(back_populates="messages")


# ---------------------------------------------------------------------------
# Tally Mappings, Pilot Metrics & Audit Events
# ---------------------------------------------------------------------------


class TallyMapping(TimestampMixin, Base):
    __tablename__ = "tally_mappings"
    __table_args__ = (UniqueConstraint("org_id", "name", name="uq_tally_mappings_org_name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    package_type: Mapped[str] = mapped_column(
        _enum_col(TallyPackageType, "tally_package_type", 24),
        default=TallyPackageType.TALLYPRIME.value,
        nullable=False,
    )
    mapping_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_by_user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )


class PilotMetric(TimestampMixin, Base):
    __tablename__ = "pilot_metrics"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    facility_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("facilities.id", ondelete="SET NULL"),
        nullable=True,
    )
    period_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("reporting_periods.id", ondelete="SET NULL"),
        nullable=True,
    )
    preparation_minutes: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    unresolved_differences_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    buyer_followup_questions_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_by_user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("organisations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    facility_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("facilities.id", ondelete="SET NULL"),
        nullable=True,
    )
    actor_user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    action: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    entity_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    summary_safe: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_safe_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
        index=True,
    )


class AnomalyReview(TimestampMixin, Base):
    __tablename__ = "anomaly_reviews"
    __table_args__ = (
        UniqueConstraint("org_id", "alert_key", name="uq_anomaly_reviews_org_alert_key"),
        Index("ix_anomaly_reviews_scope", "org_id", "facility_id", "period_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    facility_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("facilities.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    period_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("reporting_periods.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    alert_key: Mapped[str] = mapped_column(String(200), nullable=False)
    metric_type: Mapped[str] = mapped_column(String(80), nullable=False)
    severity: Mapped[str] = mapped_column(
        _enum_col(AnomalySeverity, "anomaly_severity", 24),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        _enum_col(AnomalyReviewStatus, "anomaly_review_status", 24),
        default=AnomalyReviewStatus.OPEN.value,
        nullable=False,
    )
    observed_value: Mapped[str | None] = mapped_column(String(120), nullable=True)
    expected_value: Mapped[str | None] = mapped_column(String(120), nullable=True)
    method: Mapped[str] = mapped_column(String(120), nullable=False)
    evidence_ids_json: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by_user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CarbonPassport(TimestampMixin, Base):
    __tablename__ = "carbon_passports"
    __table_args__ = (CheckConstraint("version >= 1", name="version_positive"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    # Opaque CSPRNG reference code — non-authorising lookup key only.
    reference_code: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        unique=True,
        index=True,
    )
    report_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("reports.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    report_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    supplier_org_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("organisations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    facility_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("facilities.id", ondelete="CASCADE"),
        nullable=False,
    )
    period_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("reporting_periods.id", ondelete="CASCADE"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        _enum_col(PassportStatus, "passport_status", 24),
        default=PassportStatus.ACTIVE.value,
        nullable=False,
        index=True,
    )
    passport_payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    consented_extra_fields_json: Mapped[list[str] | dict[str, Any] | None] = mapped_column(
        JSON,
        nullable=True,
    )
    issued_by_user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    superseded_by_passport_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class PassportAccessLog(Base):
    __tablename__ = "passport_access_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    passport_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("carbon_passports.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    # Store ONLY SHA-256 hash of reference code — zero raw codes, tokens, or secrets.
    reference_code_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    accessor_user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    accessor_org_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("organisations.id", ondelete="SET NULL"),
        nullable=True,
    )
    outcome: Mapped[str] = mapped_column(String(40), nullable=False)
    route: Mapped[str] = mapped_column(String(80), nullable=False)
    accessed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
        index=True,
    )


# Convenient semantic alias for callers referencing invoice lines.
InvoiceLine = ActivityRecord
