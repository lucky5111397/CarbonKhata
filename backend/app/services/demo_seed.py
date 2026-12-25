"""Isolated Kanpur Metal Works sample workspace seeder and reset helper.

All seeded factors are explicitly marked `is_illustrative=True` (`Demo v1`).
No calculated emissions or financial outputs (e.g., totals, net savings, payback)
are stored here — they must always be computed by the calculation engines.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session as ORMSession

from ..db.base import utc_now
from ..db.models import (
    AccessGrant,
    ActivityRecord,
    ActivityRevision,
    BuyerRelationship,
    CalculationSnapshot,
    ClarificationMessage,
    ClarificationThread,
    Document,
    DuplicateStatus,
    Facility,
    FactorReviewStatus,
    FactorVersion,
    ImplementationItem,
    ImportBatch,
    Invitation,
    MemberRole,
    Membership,
    MembershipStatus,
    Organisation,
    PeriodStatus,
    PilotMetric,
    RecordKind,
    Report,
    ReportRevision,
    ReportingPeriod,
    ReviewStatus,
    Scenario,
    Session as DBSession,
    TallyMapping,
    UpgradeCategory,
    UpgradeOption,
    User,
    VoucherType,
)
from ..security.audit import log_audit_event
from .ledger_service import build_duplicate_identity_key

DEMO_ORG_NAME = "Kanpur Metal Works"
DEMO_FACILITY_NAME = "Kanpur Main Plant"
DEMO_FACILITY_CODE = "KMW-01"
DEMO_PERIOD_LABEL = "November 2026"
DEMO_FACTOR_VERSION_TAG = "Demo v1"


def compute_demo_duplicate_key(
    *,
    org_id: str,
    facility_id: str,
    issuer: str,
    document_type: str,
    document_number: str,
    line_number: int,
    period_label: str,
) -> str:
    return build_duplicate_identity_key(
        org_id,
        facility_id,
        issuer,
        document_type,
        document_number,
        line_number,
        period_label,
    )


def _populate_demo_data(db: ORMSession, org: Organisation, owner_user: User) -> Facility:
    facility = Facility(
        org_id=org.id,
        name=DEMO_FACILITY_NAME,
        code=DEMO_FACILITY_CODE,
        state="Uttar Pradesh",
        industry="Metal Fabrication",
        grid_region="Northern",
        active=True,
        version=1,
    )
    db.add(facility)
    db.flush()

    period = ReportingPeriod(
        org_id=org.id,
        facility_id=facility.id,
        label=DEMO_PERIOD_LABEL,
        year=2026,
        month=11,
        start_date=date(2026, 11, 1),
        end_date=date(2026, 11, 30),
        production_quantity=None,
        production_unit=None,
        electricity_tariff_inr=Decimal("8.0000"),
        status=PeriodStatus.OPEN.value,
        version=1,
    )
    db.add(period)
    db.flush()

    demo_factors = [
        FactorVersion(
            org_id=org.id,
            code="demo_electricity",
            activity="electricity",
            scope="2",
            category="electricity",
            geography="India (Illustrative)",
            unit="kWh",
            year=2026,
            value=Decimal("0.700000"),
            ghg_basis="CO2e",
            publication="CarbonKhata Illustrative Demo Dataset",
            source_citation=(
                "Illustrative Demo v1 factor for sandbox demonstration only; "
                "not an official emission factor."
            ),
            source_url=None,
            effective_from=date(2026, 1, 1),
            effective_to=None,
            version_tag=DEMO_FACTOR_VERSION_TAG,
            is_illustrative=True,
            review_status=FactorReviewStatus.APPROVED.value,
            created_by_user_id=owner_user.id,
        ),
        FactorVersion(
            org_id=org.id,
            code="demo_diesel",
            activity="diesel",
            scope="1",
            category="fuel",
            geography="India (Illustrative)",
            unit="L",
            year=2026,
            value=Decimal("2.600000"),
            ghg_basis="CO2e",
            publication="CarbonKhata Illustrative Demo Dataset",
            source_citation=(
                "Illustrative Demo v1 factor for sandbox demonstration only; "
                "not an official emission factor."
            ),
            source_url=None,
            effective_from=date(2026, 1, 1),
            effective_to=None,
            version_tag=DEMO_FACTOR_VERSION_TAG,
            is_illustrative=True,
            review_status=FactorReviewStatus.APPROVED.value,
            created_by_user_id=owner_user.id,
        ),
        FactorVersion(
            org_id=org.id,
            code="demo_purchased_steel",
            activity="purchased_steel",
            scope="3",
            category="material",
            geography="India (Illustrative)",
            unit="kg",
            year=2026,
            value=Decimal("1.800000"),
            ghg_basis="CO2e",
            publication="CarbonKhata Illustrative Demo Dataset",
            source_citation=(
                "Illustrative Demo v1 factor for sandbox demonstration only; "
                "not an official emission factor."
            ),
            source_url=None,
            effective_from=date(2026, 1, 1),
            effective_to=None,
            version_tag=DEMO_FACTOR_VERSION_TAG,
            is_illustrative=True,
            review_status=FactorReviewStatus.APPROVED.value,
            created_by_user_id=owner_user.id,
        ),
    ]
    db.add_all(demo_factors)

    now = utc_now()
    elec_dup_key = compute_demo_duplicate_key(
        org_id=org.id,
        facility_id=facility.id,
        issuer="Grid",
        document_type="utility_bill",
        document_number="E-11",
        line_number=1,
        period_label=DEMO_PERIOD_LABEL,
    )
    diesel_dup_key = compute_demo_duplicate_key(
        org_id=org.id,
        facility_id=facility.id,
        issuer="Depot",
        document_type="fuel_log",
        document_number="D-11",
        line_number=1,
        period_label=DEMO_PERIOD_LABEL,
    )
    steel_dup_key = compute_demo_duplicate_key(
        org_id=org.id,
        facility_id=facility.id,
        issuer="Mill",
        document_type="purchase_invoice",
        document_number="S-17",
        line_number=1,
        period_label=DEMO_PERIOD_LABEL,
    )

    elec_record = ActivityRecord(
        org_id=org.id,
        facility_id=facility.id,
        period_id=period.id,
        record_kind=RecordKind.ELECTRICITY.value,
        is_internal_id=False,
        issuer="Grid",
        document_type="utility_bill",
        document_number="E-11",
        line_number=1,
        issue_date=date(2026, 11, 30),
        billing_period_start=date(2026, 11, 1),
        billing_period_end=date(2026, 11, 30),
        financial_year="FY2026-27",
        activity_name="Electricity",
        fuel_or_material_type="electricity",
        quantity=Decimal("10000"),
        original_unit="kWh",
        normalised_quantity=Decimal("10000"),
        normalised_unit="kWh",
        amount_inr=Decimal("80000.00"),
        voucher_type=VoucherType.NORMAL.value,
        source_note="Illustrative sample electricity bill (Kanpur Metal Works).",
        duplicate_key=elec_dup_key,
        duplicate_status=DuplicateStatus.UNIQUE.value,
        review_status=ReviewStatus.APPROVED.value,
        revision=1,
        version=1,
        created_by_user_id=owner_user.id,
        approved_by_user_id=owner_user.id,
        approved_at=now,
    )

    diesel_record = ActivityRecord(
        org_id=org.id,
        facility_id=facility.id,
        period_id=period.id,
        record_kind=RecordKind.FUEL_CONSUMPTION.value,
        is_internal_id=False,
        issuer="Depot",
        document_type="fuel_log",
        document_number="D-11",
        line_number=1,
        issue_date=date(2026, 11, 28),
        billing_period_start=date(2026, 11, 1),
        billing_period_end=date(2026, 11, 30),
        financial_year="FY2026-27",
        activity_name="On-site Diesel",
        fuel_or_material_type="diesel",
        quantity=Decimal("500"),
        original_unit="L",
        normalised_quantity=Decimal("500"),
        normalised_unit="L",
        amount_inr=None,
        voucher_type=VoucherType.NORMAL.value,
        source_note="Illustrative sample on-site diesel consumption log.",
        duplicate_key=diesel_dup_key,
        duplicate_status=DuplicateStatus.UNIQUE.value,
        review_status=ReviewStatus.APPROVED.value,
        revision=1,
        version=1,
        created_by_user_id=owner_user.id,
        approved_by_user_id=owner_user.id,
        approved_at=now,
    )

    steel_record = ActivityRecord(
        org_id=org.id,
        facility_id=facility.id,
        period_id=period.id,
        record_kind=RecordKind.MATERIAL_PURCHASE.value,
        is_internal_id=False,
        issuer="Mill",
        document_type="purchase_invoice",
        document_number="S-17",
        line_number=1,
        issue_date=date(2026, 11, 17),
        billing_period_start=date(2026, 11, 1),
        billing_period_end=date(2026, 11, 30),
        financial_year="FY2026-27",
        activity_name="Purchased Steel",
        fuel_or_material_type="purchased_steel",
        quantity=Decimal("1000"),
        original_unit="kg",
        normalised_quantity=Decimal("1000"),
        normalised_unit="kg",
        amount_inr=None,
        voucher_type=VoucherType.NORMAL.value,
        source_note="Illustrative sample steel purchase invoice line.",
        duplicate_key=steel_dup_key,
        duplicate_status=DuplicateStatus.UNIQUE.value,
        review_status=ReviewStatus.APPROVED.value,
        revision=1,
        version=1,
        created_by_user_id=owner_user.id,
        approved_by_user_id=owner_user.id,
        approved_at=now,
    )

    db.add_all([elec_record, diesel_record, steel_record])
    db.flush()

    steel_duplicate = ActivityRecord(
        org_id=org.id,
        facility_id=facility.id,
        period_id=period.id,
        record_kind=RecordKind.MATERIAL_PURCHASE.value,
        is_internal_id=False,
        issuer="Mill",
        document_type="purchase_invoice",
        document_number="S-17",
        line_number=1,
        issue_date=date(2026, 11, 17),
        billing_period_start=date(2026, 11, 1),
        billing_period_end=date(2026, 11, 30),
        financial_year="FY2026-27",
        activity_name="Purchased Steel",
        fuel_or_material_type="purchased_steel",
        quantity=Decimal("1000"),
        original_unit="kg",
        normalised_quantity=Decimal("1000"),
        normalised_unit="kg",
        amount_inr=None,
        voucher_type=VoucherType.NORMAL.value,
        source_note="Exact duplicate of S-17 line 1 retained for audit trail and excluded from active totals.",
        duplicate_key=steel_dup_key,
        duplicate_status=DuplicateStatus.EXACT_DUPLICATE.value,
        duplicate_of_record_id=steel_record.id,
        review_status=ReviewStatus.EXCLUDED.value,
        revision=1,
        version=1,
        created_by_user_id=owner_user.id,
    )
    db.add(steel_duplicate)

    upgrade_options = [
        UpgradeOption(
            org_id=org.id,
            facility_id=facility.id,
            name="Motor controls",
            category=UpgradeCategory.MOTOR_CONTROLS.value,
            description="Illustrative motor control upgrade option for Kanpur Metal Works sample workspace.",
            upfront_cost_inr=Decimal("84000.00"),
            annual_extra_cost_inr=Decimal("6000.00"),
            monthly_kwh_saved=Decimal("500"),
            tariff_inr_per_kwh=Decimal("8.0000"),
            lifetime_years=10,
            discount_rate=Decimal("0.10"),
            evidence_source="Illustrative Demo v1 quote",
            is_private=True,
            version=1,
            is_demo=True,
        ),
        UpgradeOption(
            org_id=org.id,
            facility_id=facility.id,
            name="LED retrofit",
            category=UpgradeCategory.LED_RETROFIT.value,
            description="Illustrative shop-floor LED lighting retrofit for Kanpur Metal Works sample workspace.",
            upfront_cost_inr=Decimal("36000.00"),
            annual_extra_cost_inr=Decimal("4800.00"),
            monthly_kwh_saved=Decimal("200"),
            tariff_inr_per_kwh=Decimal("8.0000"),
            lifetime_years=10,
            discount_rate=Decimal("0.10"),
            evidence_source="Illustrative Demo v1 quote",
            is_private=True,
            version=1,
            is_demo=True,
        ),
        UpgradeOption(
            org_id=org.id,
            facility_id=facility.id,
            name="Compressor upgrade",
            category=UpgradeCategory.COMPRESSOR_UPGRADE.value,
            description="Illustrative air compressor upgrade for Kanpur Metal Works sample workspace.",
            upfront_cost_inr=Decimal("216000.00"),
            annual_extra_cost_inr=Decimal("4800.00"),
            monthly_kwh_saved=Decimal("800"),
            tariff_inr_per_kwh=Decimal("8.0000"),
            lifetime_years=10,
            discount_rate=Decimal("0.10"),
            evidence_source="Illustrative Demo v1 quote",
            is_private=True,
            version=1,
            is_demo=True,
        ),
    ]
    db.add_all(upgrade_options)
    db.flush()
    return facility


def _clear_demo_org_contents(db: ORMSession, org_id: str) -> None:
    report_ids = list(db.scalars(select(Report.id).where(Report.org_id == org_id)).all())
    if report_ids:
        thread_ids = list(
            db.scalars(
                select(ClarificationThread.id).where(ClarificationThread.report_id.in_(report_ids))
            ).all()
        )
        if thread_ids:
            db.execute(
                delete(ClarificationMessage).where(ClarificationMessage.thread_id.in_(thread_ids))
            )
            db.execute(delete(ClarificationThread).where(ClarificationThread.id.in_(thread_ids)))
        db.execute(delete(AccessGrant).where(AccessGrant.report_id.in_(report_ids)))
        db.execute(delete(ReportRevision).where(ReportRevision.report_id.in_(report_ids)))
        db.execute(
            update(Report).where(Report.org_id == org_id).values(superseded_by_report_id=None)
        )
        db.execute(delete(Report).where(Report.org_id == org_id))

    db.execute(delete(ImplementationItem).where(ImplementationItem.org_id == org_id))
    db.execute(delete(Scenario).where(Scenario.org_id == org_id))
    db.execute(delete(UpgradeOption).where(UpgradeOption.org_id == org_id))
    db.execute(delete(CalculationSnapshot).where(CalculationSnapshot.org_id == org_id))

    record_ids = list(
        db.scalars(select(ActivityRecord.id).where(ActivityRecord.org_id == org_id)).all()
    )
    if record_ids:
        db.execute(delete(ActivityRevision).where(ActivityRevision.record_id.in_(record_ids)))
        db.execute(
            update(ActivityRecord)
            .where(ActivityRecord.org_id == org_id)
            .values(duplicate_of_record_id=None, linked_purchase_record_id=None)
        )
        db.execute(delete(ActivityRecord).where(ActivityRecord.org_id == org_id))

    db.execute(delete(ImportBatch).where(ImportBatch.org_id == org_id))
    db.execute(delete(Document).where(Document.org_id == org_id))
    db.execute(delete(PilotMetric).where(PilotMetric.org_id == org_id))
    db.execute(delete(TallyMapping).where(TallyMapping.org_id == org_id))
    db.execute(delete(Invitation).where(Invitation.org_id == org_id))
    db.execute(delete(BuyerRelationship).where(BuyerRelationship.supplier_org_id == org_id))
    db.execute(delete(FactorVersion).where(FactorVersion.org_id == org_id))
    db.execute(delete(ReportingPeriod).where(ReportingPeriod.org_id == org_id))

    db.execute(
        update(DBSession)
        .where(DBSession.active_org_id == org_id)
        .values(active_facility_id=None)
    )
    db.execute(delete(Facility).where(Facility.org_id == org_id))
    db.flush()


def seed_demo_workspace(db: ORMSession, owner_user: User) -> Organisation:
    """Return the caller's isolated Kanpur Metal Works sample org, creating it if absent."""
    existing_org = db.scalar(
        select(Organisation).where(
            Organisation.is_demo_sandbox.is_(True),
            Organisation.demo_owner_user_id == owner_user.id,
        )
    )
    if existing_org is not None:
        membership = db.scalar(
            select(Membership).where(
                Membership.org_id == existing_org.id,
                Membership.user_id == owner_user.id,
            )
        )
        if membership is None:
            db.add(
                Membership(
                    org_id=existing_org.id,
                    user_id=owner_user.id,
                    role=MemberRole.OWNER.value,
                    facility_scope_json=None,
                    status=MembershipStatus.ACTIVE.value,
                )
            )
            db.flush()
        return existing_org

    org = Organisation(
        name=DEMO_ORG_NAME,
        industry="Metal Fabrication",
        state="Uttar Pradesh",
        currency="INR",
        electricity_tariff_inr=Decimal("8.0000"),
        available_budget_inr=Decimal("100000.00"),
        is_demo_sandbox=True,
        demo_owner_user_id=owner_user.id,
        onboarding_completed=True,
        version=1,
    )
    db.add(org)
    db.flush()

    db.add(
        Membership(
            org_id=org.id,
            user_id=owner_user.id,
            role=MemberRole.OWNER.value,
            facility_scope_json=None,
            status=MembershipStatus.ACTIVE.value,
        )
    )
    db.flush()

    facility = _populate_demo_data(db, org, owner_user)

    log_audit_event(
        db,
        action="demo.seeded",
        entity_type="organisation",
        entity_id=org.id,
        org_id=org.id,
        facility_id=facility.id,
        actor_user_id=owner_user.id,
        summary_safe="Created isolated Kanpur Metal Works sample workspace (Demo v1).",
        metadata={"is_demo_sandbox": True, "factor_version": DEMO_FACTOR_VERSION_TAG},
    )
    db.flush()
    return org


def reset_demo_workspace(db: ORMSession, org_id: str, owner_user: User) -> Organisation:
    """Reset ONLY an isolated demo sandbox organisation owned by owner_user."""
    org = db.get(Organisation, org_id)
    if org is None:
        raise ValueError("Demo organisation not found.")
    if not org.is_demo_sandbox:
        raise PermissionError("Refusing to reset a non-demo organisation.")
    if org.demo_owner_user_id != owner_user.id:
        raise PermissionError("Only the demo sandbox owner may reset this workspace.")

    _clear_demo_org_contents(db, org.id)

    org.name = DEMO_ORG_NAME
    org.industry = "Metal Fabrication"
    org.state = "Uttar Pradesh"
    org.currency = "INR"
    org.electricity_tariff_inr = Decimal("8.0000")
    org.available_budget_inr = Decimal("100000.00")
    org.onboarding_completed = True
    org.version = (org.version or 1) + 1
    db.flush()

    facility = _populate_demo_data(db, org, owner_user)

    db.execute(
        update(DBSession)
        .where(DBSession.active_org_id == org.id)
        .values(active_facility_id=facility.id)
    )

    log_audit_event(
        db,
        action="demo.reset",
        entity_type="organisation",
        entity_id=org.id,
        org_id=org.id,
        facility_id=facility.id,
        actor_user_id=owner_user.id,
        summary_safe="Reset isolated Kanpur Metal Works sample workspace (Demo v1).",
        metadata={"is_demo_sandbox": True, "factor_version": DEMO_FACTOR_VERSION_TAG},
    )
    db.flush()
    return org
