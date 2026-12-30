"""Comprehensive integration, security, RBAC, lifecycle, and independent math tests.

Strict isolation invariants:
- Uses an isolated temporary SQLite database and temporary PRIVATE_STORAGE_DIR per test.
- Never touches backend/.data/carbonkhata.db, backend/.data/private_uploads, or .env files.
- Disables load_dotenv and clears provider keys so ZERO real AI provider calls can occur.
- Independent math fixtures live strictly inside this test module, never in user workspaces.
"""

from __future__ import annotations

import io
import json
import sqlite3
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, Tuple

import pytest
from alembic import command
from alembic.config import Config as AlembicConfig
from fastapi.testclient import TestClient

from app.config import get_settings, reset_settings_cache
from app.db.base import Base
from app.db.models import (
    AccessGrant,
    ActivityRecord,
    BuyerRelationship,
    FactorVersion,
    Organisation,
    Report,
    ReportRevision,
)
from app.db.session import SessionLocal, configure_engine, dispose_engine
from app.services.ai_provider import reset_provider_state
from app.services.circular_recommender import evaluate_upgrade_options
from app.services.emission_engine import calculate_ledger_emissions
from app.services.factor_registry import FactorEntry
from app.services.report_service import BUYER_ALLOWED_FIELDS, filter_buyer_allowlist

BACKEND_DIR = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Isolated test harness (zero live DB, zero real AI keys)
# ---------------------------------------------------------------------------


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_final.db"
    storage_dir = tmp_path / "private_uploads"
    storage_dir.mkdir(parents=True, exist_ok=True)
    db_url = f"sqlite:///{db_file.resolve().as_posix()}"

    # Prevent dotenv from populating real keys from backend/.env.
    monkeypatch.setattr("app.config.load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_MODE", "sqlite_dev")
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("PRIVATE_STORAGE_DIR", str(storage_dir))
    monkeypatch.setenv("COOKIE_SECURE", "false")
    monkeypatch.setenv("SESSION_SECRET", "final-qa-ephemeral-secret-key-not-for-prod-12345")
    monkeypatch.setenv("AMD_TOKENLAB_API_KEY", " ")
    monkeypatch.setenv("GEMINI_API_KEY", " ")
    monkeypatch.setenv("AMD_TOKENLAB_BASE_URL", "https://api.tokenlab.amd.com/v1")
    monkeypatch.setenv("TALLY_CONNECTOR_URL", "")
    reset_settings_cache()
    reset_provider_state()

    settings = get_settings()
    assert not settings.is_amd_configured
    assert not settings.is_gemini_configured

    engine = configure_engine(db_url)
    import app.db.models  # noqa: F401 - register metadata

    Base.metadata.create_all(bind=engine)
    from app.main import app

    client = TestClient(app)
    try:
        yield {
            "client": client,
            "app": app,
            "db_file": db_file,
            "db_url": db_url,
            "storage_dir": storage_dir,
        }
    finally:
        client.close()
        dispose_engine()
        reset_settings_cache()
        reset_provider_state()


def _csrf(client: TestClient) -> str:
    r = client.get("/api/auth/csrf")
    assert r.status_code == 200, r.text
    return r.json()["csrf_token"]


def _signup_user(
    app,
    *,
    email: str,
    full_name: str,
    org_name: str,
    facility_name: str = "Main Unit",
    password: str = "StrongPass!2026",
    preferred_language: str = "en",
) -> Tuple[TestClient, Dict[str, Any]]:
    c = TestClient(app)
    csrf = _csrf(c)
    r = c.post(
        "/api/auth/signup",
        headers={"X-CSRF-Token": csrf},
        json={
            "email": email,
            "password": password,
            "full_name": full_name,
            "org_name": org_name,
            "facility_name": facility_name,
            "preferred_language": preferred_language,
        },
    )
    assert r.status_code == 201, r.text
    return c, r.json()


def _h(c: TestClient) -> Dict[str, str]:
    token = c.cookies.get("ck_csrf") or _csrf(c)
    return {"X-CSRF-Token": token}


def _create_period(
    c: TestClient,
    facility_id: str,
    label: str = "November 2026",
    start_date: str = "2026-11-01",
    end_date: str = "2026-11-30",
    production_quantity: float | None = 1000.0,
    production_unit: str | None = "units",
) -> Dict[str, Any]:
    r = c.post(
        "/api/orgs/periods",
        headers=_h(c),
        json={
            "facility_id": facility_id,
            "label": label,
            "start_date": start_date,
            "end_date": end_date,
            "production_quantity": production_quantity,
            "production_unit": production_unit,
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def _create_and_approve_factor(
    c: TestClient,
    *,
    code: str,
    activity: str,
    scope: int,
    category: str,
    unit: str,
    value: float,
    version_tag: str = "QA-v1",
    is_illustrative: bool = False,
) -> Dict[str, Any]:
    r = c.post(
        "/api/factors/",
        headers=_h(c),
        json={
            "code": code,
            "activity": activity,
            "scope": scope,
            "category": category,
            "geography": "India",
            "unit": unit,
            "year": 2026,
            "value": value,
            "ghg_basis": "CO2e",
            "publication": "QA Fixture Source",
            "source_citation": "Independent QA test fixture (not real production factor)",
            "effective_from": "2026-01-01",
            "version_tag": version_tag,
            "is_illustrative": is_illustrative,
        },
    )
    assert r.status_code == 201, r.text
    fac = r.json()
    assert fac["review_status"] == "draft"
    rev = c.patch(
        f"/api/factors/{fac['id']}/review",
        headers=_h(c),
        json={"review_status": "approved"},
    )
    assert rev.status_code == 200, rev.text
    approved = rev.json()
    assert approved["review_status"] == "approved"
    return approved


def _approve_record(c: TestClient, record: Dict[str, Any]) -> Dict[str, Any]:
    r = c.post(
        f"/api/ledger/records/{record['id']}/resolve",
        headers=_h(c),
        json={"resolution": "mark_approved", "version": record["version"], "reason": "QA approve"},
    )
    assert r.status_code == 200, r.text
    return r.json()


def _setup_shared_report_with_buyer(app) -> Dict[str, Any]:
    """Create supplier owner + approved buyer relationship + shared report + buyer user."""
    owner_c, owner_me = _signup_user(
        app, email="sup-owner@example.com", full_name="Supplier Owner", org_name="Acme Metals"
    )
    fac_id = owner_me["active_facility"]["id"]
    org_id = owner_me["active_org"]["id"]
    period = _create_period(owner_c, fac_id, "November 2026", "2026-11-01", "2026-11-30", 500.0, "kg")

    _create_and_approve_factor(
        owner_c, code="qa_elec", activity="electricity", scope=2, category="electricity", unit="kWh", value=0.60
    )
    rec = owner_c.post(
        "/api/ledger/records",
        headers=_h(owner_c),
        json={
            "facility_id": fac_id,
            "period_id": period["id"],
            "record_kind": "electricity",
            "activity_name": "Grid Electricity",
            "fuel_or_material_type": "electricity",
            "issuer": "State Discom",
            "document_type": "utility_bill",
            "document_number": "BILL-1",
            "line_number": 1,
            "quantity": 1200,
            "original_unit": "kWh",
            "amount_inr": 9600,
        },
    )
    assert rec.status_code == 201, rec.text
    _approve_record(owner_c, rec.json())

    calc = owner_c.get(f"/api/ledger/calculate?facility_id={fac_id}&period_id={period['id']}&persist=true")
    assert calc.status_code == 200, calc.text
    snap_id = calc.json()["snapshot_id"]

    rep_res = owner_c.post(
        "/api/reports/",
        headers=_h(owner_c),
        json={
            "facility_id": fac_id,
            "period_id": period["id"],
            "title": "Acme Nov 2026 Buyer Summary",
            "report_type": "buyer_report",
            "calculation_snapshot_id": snap_id,
            "boundary_note": "Scope 2 electricity only",
        },
    )
    assert rep_res.status_code == 201, rep_res.text
    rep = rep_res.json()

    # Transition: draft -> ready_for_approval -> approved -> shared
    for target in ("ready_for_approval", "approved", "shared"):
        tr = owner_c.post(
            f"/api/reports/{rep['id']}/transition",
            headers=_h(owner_c),
            json={"target_status": target, "version": rep["version"]},
        )
        assert tr.status_code == 200, f"{target}: {tr.status_code} {tr.text}"
        rep = tr.json()
    assert rep["status"] == "shared"

    # Buyer relationship pending -> approved
    rel_res = owner_c.post(
        "/api/orgs/buyer-relationships",
        headers=_h(owner_c),
        json={"buyer_label": "Global Buyer Co", "buyer_email": "buyer@example.com"},
    )
    assert rel_res.status_code == 201, rel_res.text
    rel = rel_res.json()
    assert rel["status"] == "pending"

    rel_app = owner_c.patch(
        f"/api/orgs/buyer-relationships/{rel['id']}",
        headers=_h(owner_c),
        json={"status": "approved"},
    )
    assert rel_app.status_code == 200, rel_app.text
    rel = rel_app.json()
    assert rel["status"] == "approved"

    # Invite buyer linked to buyer_relationship_id
    inv_res = owner_c.post(
        "/api/orgs/invitations",
        headers=_h(owner_c),
        json={
            "email_hint": "buyer@example.com",
            "role": "buyer_reviewer",
            "buyer_relationship_id": rel["id"],
            "expires_in_hours": 24,
        },
    )
    assert inv_res.status_code == 201, inv_res.text
    inv = inv_res.json()
    assert inv["buyer_relationship_id"] == rel["id"]
    token = inv["token_once"]
    assert token

    # Buyer signs up, accepts invitation, switches context to supplier org as buyer_reviewer
    buyer_c, buyer_me = _signup_user(
        app, email="buyer@example.com", full_name="Buyer Reviewer", org_name="Global Buyer Co"
    )
    acc = buyer_c.post(
        "/api/orgs/invitations/accept",
        headers=_h(buyer_c),
        json={"token": token},
    )
    assert acc.status_code == 200, acc.text
    acc_data = acc.json()
    assert acc_data["org_id"] == org_id
    assert acc_data["role"] == "buyer_reviewer"
    assert acc_data["buyer_relationship_id"] == rel["id"]

    sw = buyer_c.post(
        "/api/auth/switch-context",
        headers=_h(buyer_c),
        json={"org_id": org_id},
    )
    assert sw.status_code == 200, sw.text
    assert sw.json()["role"] == "buyer_reviewer"

    # Grant access on the approved/shared revision
    grant_res = owner_c.post(
        f"/api/reports/{rep['id']}/grants",
        headers=_h(owner_c),
        json={
            "buyer_relationship_id": rel["id"],
            "buyer_user_id": buyer_me["user"]["id"],
            "report_revision": rep["current_revision"],
        },
    )
    assert grant_res.status_code == 201, grant_res.text
    grant = grant_res.json()

    return {
        "owner_c": owner_c,
        "owner_me": owner_me,
        "buyer_c": buyer_c,
        "buyer_me": buyer_me,
        "org_id": org_id,
        "facility_id": fac_id,
        "period": period,
        "record": rec.json(),
        "report": rep,
        "relationship": rel,
        "grant": grant,
    }


# ---------------------------------------------------------------------------
# Section 5: Alembic migration verification on brand-new temp SQLite DB
# ---------------------------------------------------------------------------


def test_alembic_upgrade_head_fresh_sqlite_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "alembic_fresh.db"
    db_url = f"sqlite:///{db_file.resolve().as_posix()}"
    monkeypatch.setattr("app.config.load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_MODE", "sqlite_dev")
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("PRIVATE_STORAGE_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("SESSION_SECRET", "alembic-test-secret-1234567890")
    monkeypatch.setenv("AMD_TOKENLAB_API_KEY", " ")
    monkeypatch.setenv("GEMINI_API_KEY", " ")
    reset_settings_cache()

    cfg = AlembicConfig(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    try:
        command.upgrade(cfg, "head")
        conn = sqlite3.connect(str(db_file))
        try:
            tables = {
                row[0]
                for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            }
            expected_tables = {
                "alembic_version",
                "users",
                "sessions",
                "organisations",
                "memberships",
                "facilities",
                "reporting_periods",
                "invitations",
                "buyer_relationships",
                "documents",
                "import_batches",
                "activity_records",
                "activity_revisions",
                "factor_versions",
                "calculation_snapshots",
                "upgrade_options",
                "scenarios",
                "implementation_items",
                "reports",
                "report_revisions",
                "access_grants",
                "clarification_threads",
                "clarification_messages",
                "tally_mappings",
                "pilot_metrics",
                "audit_events",
                "anomaly_reviews",
                "buyer_targets",
                "buyer_target_revisions",
                "financing_scenarios",
                "implementation_revisions",
                "carbon_passports",
                "passport_access_logs",
            }
            missing = expected_tables - tables
            assert not missing, f"Missing migrated tables: {missing}"

            version = conn.execute("SELECT version_num FROM alembic_version").fetchone()[0]
            assert version == "0003_phase2_targets_financing_passport"

            # Verify key CHECK constraint on buyer_relationships.status
            rel_ddl = conn.execute(
                "SELECT sql FROM sqlite_master WHERE type='table' AND name='buyer_relationships'"
            ).fetchone()[0]
            assert "pending" in rel_ddl and "approved" in rel_ddl and "revoked" in rel_ddl

            # Verify indexes exist
            indexes = {
                row[0]
                for row in conn.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()
            }
            assert any("activity_records" in idx for idx in indexes)
            assert any("users" in idx or "email" in idx for idx in indexes)
        finally:
            conn.close()
    finally:
        reset_settings_cache()


# ---------------------------------------------------------------------------
# Section 6: Independent Math Verification Fixtures (test-only!)
# ---------------------------------------------------------------------------


def test_section6_independent_emissions_and_duplicate_math(isolated_env):
    c, me = _signup_user(
        isolated_env["app"],
        email="math@example.com",
        full_name="Math Owner",
        org_name="Independent Fixture Works",
    )
    fac_id = me["active_facility"]["id"]
    period = _create_period(c, fac_id, "Dec 2026", "2026-12-01", "2026-12-31", 1000.0, "units")

    # Approve exact independent fixture factors: 0.60, 2.50, 1.60
    _create_and_approve_factor(
        c, code="fix_elec", activity="electricity", scope=2, category="electricity", unit="kWh", value=0.60
    )
    _create_and_approve_factor(
        c, code="fix_diesel", activity="diesel", scope=1, category="fuel", unit="L", value=2.50
    )
    _create_and_approve_factor(
        c, code="fix_mat", activity="raw_material", scope=3, category="material", unit="kg", value=1.60
    )

    records_payload = [
        {
            "facility_id": fac_id,
            "period_id": period["id"],
            "record_kind": "electricity",
            "activity_name": "Grid Electricity",
            "fuel_or_material_type": "electricity",
            "issuer": "GridCo",
            "document_type": "utility_bill",
            "document_number": "INV-E-1",
            "line_number": 1,
            "quantity": 1200,
            "original_unit": "kWh",
        },
        {
            "facility_id": fac_id,
            "period_id": period["id"],
            "record_kind": "fuel_consumption",
            "activity_name": "Generator Diesel",
            "fuel_or_material_type": "diesel",
            "issuer": "FuelDepot",
            "document_type": "fuel_log",
            "document_number": "LOG-D-1",
            "line_number": 1,
            "quantity": 100,
            "original_unit": "L",
        },
        {
            "facility_id": fac_id,
            "period_id": period["id"],
            "record_kind": "material_purchase",
            "activity_name": "Input Material",
            "fuel_or_material_type": "raw_material",
            "issuer": "MatVendor",
            "document_type": "purchase_invoice",
            "document_number": "INV-M-1",
            "line_number": 1,
            "quantity": 250,
            "original_unit": "kg",
        },
        # Exact duplicate of material invoice -> must be excluded from active total!
        {
            "facility_id": fac_id,
            "period_id": period["id"],
            "record_kind": "material_purchase",
            "activity_name": "Input Material",
            "fuel_or_material_type": "raw_material",
            "issuer": "MatVendor",
            "document_type": "purchase_invoice",
            "document_number": "INV-M-1",
            "line_number": 1,
            "quantity": 250,
            "original_unit": "kg",
        },
    ]
    for body in records_payload:
        r = c.post("/api/ledger/records", headers=_h(c), json=body)
        assert r.status_code == 201, r.text

    calc = c.get(f"/api/ledger/calculate?facility_id={fac_id}&period_id={period['id']}")
    assert calc.status_code == 200, calc.text
    res = calc.json()
    # 720 kg + 250 kg + 400 kg = 1370 kg = 1.37 tCO2e
    assert Decimal(res["exact_totals"]["scope2_tco2e"]) == Decimal("0.72")
    assert Decimal(res["exact_totals"]["scope1_tco2e"]) == Decimal("0.25")
    assert Decimal(res["exact_totals"]["scope3_tco2e"]) == Decimal("0.4")
    assert Decimal(res["exact_totals"]["total_tco2e"]) == Decimal("1.37")
    assert Decimal(res["exact_totals"]["excluded_tco2e"]) == Decimal("0.4")
    assert Decimal(res["exact_totals"]["raw_including_duplicates_tco2e"]) == Decimal("1.77")
    assert res["total_tco2e"] == 1.37
    assert res["is_partial"] is False
    c.close()


def test_section6_independent_investment_and_discount_rate_math(isolated_env):
    c, me = _signup_user(
        isolated_env["app"],
        email="invmath@example.com",
        full_name="Inv Owner",
        org_name="Inv Fixture Works",
    )
    fac_id = me["active_facility"]["id"]

    # Non-demo org with NO tariff configured must reject optimize without explicit tariff (422)
    bad_opt = c.post(
        "/api/planning/optimize",
        headers=_h(c),
        json={"budget_inr": 50000, "electricity_factor_kg_per_kwh": 0.60},
    )
    assert bad_opt.status_code == 422, bad_opt.text

    # Add fixture option: upfront ₹9600, 60 kWh/mo, extra cost ₹960/yr
    opt_res = c.post(
        "/api/planning/options",
        headers=_h(c),
        json={
            "facility_id": fac_id,
            "name": "Fixture Motor Tune",
            "category": "custom",
            "upfront_cost_inr": 9600,
            "annual_extra_cost_inr": 960,
            "monthly_kwh_saved": 60,
            "lifetime_years": 5,
            "discount_rate": 0.005,
        },
    )
    assert opt_res.status_code == 201, opt_res.text

    # Tariff ₹8/kWh: gross ₹5760, net ₹4800, payback 24 mo, simple return 50%, discount 0.5% (0.005)
    r8 = c.post(
        "/api/planning/optimize",
        headers=_h(c),
        json={
            "facility_id": fac_id,
            "budget_inr": 20000,
            "electricity_tariff_inr_per_kwh": 8.0,
            "electricity_factor_kg_per_kwh": 0.60,
            "discount_rate": 0.005,
            "lifetime_years": 5,
        },
    )
    assert r8.status_code == 200, r8.text
    d8 = r8.json()
    o8 = d8["all_options"][0]
    assert Decimal(o8["exact"]["annual_gross_savings_inr"]) == Decimal("5760")
    assert Decimal(o8["exact"]["annual_net_savings_inr"]) == Decimal("4800")
    assert Decimal(o8["exact"]["simple_payback_months"]) == Decimal("24")
    assert Decimal(o8["exact"]["simple_annual_return_pct"]) == Decimal("50")
    assert o8["discount_rate"] == pytest.approx(0.005)
    assert d8["portfolio"]["blended_payback_months"] == 24.0

    # Tariff ₹10/kWh: gross ₹7200, net ₹6240, payback ~18.4615... mo before rounding, discount 1% (0.01)
    r10 = c.post(
        "/api/planning/optimize",
        headers=_h(c),
        json={
            "facility_id": fac_id,
            "budget_inr": 20000,
            "electricity_tariff_inr_per_kwh": 10.0,
            "electricity_factor_kg_per_kwh": 0.60,
            "discount_rate": 0.01,
            "lifetime_years": 5,
        },
    )
    assert r10.status_code == 200, r10.text
    o10 = r10.json()["all_options"][0]
    assert Decimal(o10["exact"]["annual_gross_savings_inr"]) == Decimal("7200")
    assert Decimal(o10["exact"]["annual_net_savings_inr"]) == Decimal("6240")
    pb_exact = Decimal(o10["exact"]["simple_payback_months"])
    assert abs(pb_exact - Decimal("18.4615384615")) < Decimal("0.0001")
    assert o10["simple_payback_months"] == 18.5
    assert o10["discount_rate"] == pytest.approx(0.01)

    # Edge cases: negative net savings ineligible & budget restriction
    neg_res = evaluate_upgrade_options(
        [
            {
                "id": "neg-1",
                "name": "Negative Savings",
                "upfront_cost_inr": "10000",
                "monthly_kwh_saved": "5",
                "annual_extra_cost_inr": "1000",
            },
            {
                "id": "over-budget",
                "name": "Expensive Option",
                "upfront_cost_inr": "50000",
                "monthly_kwh_saved": "100",
                "annual_extra_cost_inr": "0",
            },
        ],
        budget_inr="20000",
        default_tariff_inr="8",
        electricity_factor_kg_per_kwh="0.60",
    )
    by_id = {o["id"]: o for o in neg_res["all_options"]}
    assert by_id["neg-1"]["eligible"] is False
    assert "negative_or_zero_savings" in by_id["neg-1"]["ineligible_reason_codes"]
    assert by_id["over-budget"]["eligible"] is False
    assert "exceeds_budget" in by_id["over-budget"]["ineligible_reason_codes"]
    assert neg_res["portfolio"]["selected_count"] == 0
    c.close()


def test_section6_multiple_bills_unit_conversions_zero_readings_and_missing_factors():
    factors = [
        FactorEntry(
            code="t_elec",
            activity="electricity",
            scope=2,
            category="electricity",
            geography="India",
            unit="kWh",
            year=2026,
            value=Decimal("0.60"),
            ghg_basis="CO2e",
            publication="Test",
            source_citation="Test",
            source_url=None,
            effective_from=None,
            effective_to=None,
            version_tag="T1",
            is_illustrative=False,
            review_status="approved",
        ),
        FactorEntry(
            code="t_diesel",
            activity="diesel",
            scope=1,
            category="fuel",
            geography="India",
            unit="L",
            year=2026,
            value=Decimal("2.50"),
            ghg_basis="CO2e",
            publication="Test",
            source_citation="Test",
            source_url=None,
            effective_from=None,
            effective_to=None,
            version_tag="T1",
            is_illustrative=False,
            review_status="approved",
        ),
        FactorEntry(
            code="t_steel",
            activity="steel",
            scope=3,
            category="material",
            geography="India",
            unit="kg",
            year=2026,
            value=Decimal("1.60"),
            ghg_basis="CO2e",
            publication="Test",
            source_citation="Test",
            source_url=None,
            effective_from=None,
            effective_to=None,
            version_tag="T1",
            is_illustrative=False,
            review_status="approved",
        ),
    ]
    records = [
        {"id": "e1", "record_kind": "electricity", "activity_type": "electricity", "issuer": "G", "document_number": "E1", "line_number": 1, "quantity": "1.2", "unit": "MWh", "review_status": "approved"},
        {"id": "e2", "record_kind": "electricity", "activity_type": "electricity", "issuer": "G", "document_number": "E2", "line_number": 1, "quantity": "0", "unit": "kWh", "review_status": "approved"},
        {"id": "e3", "record_kind": "electricity", "activity_type": "electricity", "issuer": "G", "document_number": "E3", "line_number": 1, "quantity": "300", "unit": "kWh", "review_status": "approved"},
        {"id": "f1", "record_kind": "fuel_consumption", "activity_type": "diesel", "issuer": "D", "document_number": "F1", "line_number": 1, "quantity": "0.1", "unit": "kL", "review_status": "approved"},
        {"id": "m1", "record_kind": "material_purchase", "activity_type": "steel", "issuer": "S", "document_number": "M1", "line_number": 1, "quantity": "0.25", "unit": "tonne", "review_status": "approved"},
        # Unknown activity with no factor -> must be flagged missing_factors & is_partial=True!
        {"id": "u1", "record_kind": "material_purchase", "activity_type": "unmapped_exotic_resin", "issuer": "X", "document_number": "U1", "line_number": 1, "quantity": "10", "unit": "kg", "review_status": "approved"},
    ]
    res = calculate_ledger_emissions(records, factors=factors, period="2026-12", approved_only=True)
    # 1.2 MWh = 1200 kWh + 0 + 300 = 1500 kWh * 0.60 = 900 kg = 0.90 tCO2e
    assert Decimal(res["exact_totals"]["scope2_tco2e"]) == Decimal("0.9")
    # 0.1 kL = 100 L * 2.50 = 250 kg = 0.25 tCO2e
    assert Decimal(res["exact_totals"]["scope1_tco2e"]) == Decimal("0.25")
    # 0.25 tonne = 250 kg * 1.60 = 400 kg = 0.40 tCO2e
    assert Decimal(res["exact_totals"]["scope3_tco2e"]) == Decimal("0.4")
    assert Decimal(res["exact_totals"]["total_tco2e"]) == Decimal("1.55")
    assert res["is_partial"] is True
    assert len(res["missing_factors"]) == 1
    assert res["missing_factors"][0]["record_id"] == "u1"
    # Zero reading (e2) is included as a valid reading with 0 kg
    e2_line = next(x for x in res["inclusions"] if x["record_id"] == "e2")
    assert Decimal(e2_line["emissions_kg"]) == Decimal("0")


# ---------------------------------------------------------------------------
# Section 2A: Buyer relationships, invites, grants, expiry, revocation, rollup, chat
# ---------------------------------------------------------------------------


def test_2a_buyer_lifecycle_revocation_expiry_old_grant_and_allowlist(isolated_env):
    ctx = _setup_shared_report_with_buyer(isolated_env["app"])
    owner_c, buyer_c = ctx["owner_c"], ctx["buyer_c"]
    rep, rel, grant = ctx["report"], ctx["relationship"], ctx["grant"]

    # Buyer can see feed, rollup filtered by period, report, revisions, export CSV/JSON, and chat
    feed = buyer_c.get("/api/reports/buyer/feed")
    assert feed.status_code == 200 and len(feed.json()) == 1
    payload = feed.json()[0]["payload"]
    assert set(payload.keys()).issubset(BUYER_ALLOWED_FIELDS)
    assert "amount_inr" not in json.dumps(payload).lower()
    assert "bill-1" not in json.dumps(payload).lower()
    assert "state discom" not in json.dumps(payload).lower()

    rollup_match = buyer_c.get("/api/reports/buyer/rollup?period=November%202026")
    assert rollup_match.status_code == 200
    assert rollup_match.json()["included_report_count"] == 1
    rollup_miss = buyer_c.get("/api/reports/buyer/rollup?period=January%202025")
    assert rollup_miss.status_code == 200
    assert rollup_miss.json()["included_report_count"] == 0

    exp_json = buyer_c.get(f"/api/reports/{rep['id']}/export/json")
    assert exp_json.status_code == 200
    parsed_json = json.loads(exp_json.text)
    assert set(parsed_json.keys()) == {"generated_at", "reporting_period", "report"}
    assert set(parsed_json["report"].keys()).issubset(BUYER_ALLOWED_FIELDS)
    filter_buyer_allowlist(parsed_json["report"])

    exp_csv = buyer_c.get(f"/api/reports/{rep['id']}/export/csv")
    assert exp_csv.status_code == 200
    assert "9600" not in exp_csv.text and "BILL-1" not in exp_csv.text

    # Buyer cannot access private supplier routes
    assert buyer_c.get("/api/ledger/records").status_code == 403
    assert buyer_c.get("/api/planning/options").status_code == 403
    assert buyer_c.get("/api/documents/").status_code == 403

    # Buyer chat sees strictly allowlisted summary (even if buyer injects fake audit_input!)
    bchat = buyer_c.post(
        "/api/chat",
        headers=_h(buyer_c),
        json={
            "messages": [{"role": "user", "content": "Summarize shared reports"}],
            "audit_input": {"facility_name": "INJECTED", "industry_type": "textile", "stages": []},
        },
    )
    assert bchat.status_code == 200, bchat.text
    assert "INJECTED" not in bchat.json()["reply"]
    assert "0.72" in bchat.json()["reply"] or "Acme" in bchat.json()["reply"]

    # Clarifications work while shared & granted
    th = buyer_c.post(
        f"/api/reports/{rep['id']}/clarifications",
        headers=_h(buyer_c),
        json={"subject": "Boundary?", "body": "Please confirm period boundary."},
    )
    assert th.status_code == 201, th.text
    thread_id = th.json()["id"]

    # Old grant pinning: insert a newer unapproved revision row directly and verify buyer never sees it
    db = SessionLocal()
    try:
        unapproved_rev = ReportRevision(
            report_id=rep["id"],
            revision=rep["current_revision"] + 1,
            status_at_snapshot="draft",
            allowlisted_payload_json={**payload, "total_tco2e": 999.99},
            factor_versions_json=[],
        )
        db.add(unapproved_rev)
        db.commit()
    finally:
        db.close()

    revs_seen = buyer_c.get(f"/api/reports/{rep['id']}/revisions")
    assert revs_seen.status_code == 200
    assert all(rv["payload"]["total_tco2e"] != 999.99 for rv in revs_seen.json())
    assert buyer_c.get(f"/api/reports/{rep['id']}").json()["payload"]["total_tco2e"] != 999.99

    # Rejecting a new pending relationship persists revoked cleanly
    rel2 = owner_c.post(
        "/api/orgs/buyer-relationships",
        headers=_h(owner_c),
        json={"buyer_label": "Rejected Buyer"},
    ).json()
    rej = owner_c.patch(
        f"/api/orgs/buyer-relationships/{rel2['id']}",
        headers=_h(owner_c),
        json={"status": "rejected"},
    )
    assert rej.status_code == 200 and rej.json()["status"] == "revoked"
    # Invite against revoked/rejected relationship must fail (409)
    bad_inv = owner_c.post(
        "/api/orgs/invitations",
        headers=_h(owner_c),
        json={"role": "buyer_reviewer", "buyer_relationship_id": rel2["id"]},
    )
    assert bad_inv.status_code == 409

    # Expired grant blocks ALL buyer routes and chat
    db = SessionLocal()
    try:
        g_row = db.get(AccessGrant, grant["id"])
        g_row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        db.commit()
    finally:
        db.close()

    assert buyer_c.get("/api/reports/buyer/feed").json() == []
    assert buyer_c.get("/api/reports/buyer/rollup").json()["included_report_count"] == 0
    assert buyer_c.get(f"/api/reports/{rep['id']}").status_code == 403
    assert buyer_c.get(f"/api/reports/{rep['id']}/revisions").status_code == 403
    assert buyer_c.get(f"/api/reports/{rep['id']}/export/json").status_code == 403
    assert buyer_c.get(f"/api/reports/{rep['id']}/clarifications").status_code == 403
    assert (
        buyer_c.post(
            f"/api/reports/clarifications/{thread_id}/messages",
            headers=_h(buyer_c),
            json={"body": "Can I still reply?"},
        ).status_code
        == 403
    )
    exp_chat = buyer_c.post(
        "/api/chat",
        headers=_h(buyer_c),
        json={"messages": [{"role": "user", "content": "Show my report"}]},
    )
    assert exp_chat.status_code == 200
    assert "0.72" not in exp_chat.json()["reply"]

    # Un-expire grant, then revoke grant -> blocks ALL buyer routes again
    db = SessionLocal()
    try:
        g_row = db.get(AccessGrant, grant["id"])
        g_row.expires_at = None
        db.commit()
    finally:
        db.close()
    assert len(buyer_c.get("/api/reports/buyer/feed").json()) == 1

    rev_g = owner_c.delete(f"/api/reports/{rep['id']}/grants/{grant['id']}", headers=_h(owner_c))
    assert rev_g.status_code == 200
    assert buyer_c.get("/api/reports/buyer/feed").json() == []
    assert buyer_c.get(f"/api/reports/{rep['id']}").status_code == 403
    assert buyer_c.get(f"/api/reports/{rep['id']}/export/csv").status_code == 403

    # Re-issue grant via relationship, then revoke relationship -> blocks immediately
    g2 = owner_c.post(
        f"/api/reports/{rep['id']}/grants",
        headers=_h(owner_c),
        json={"buyer_relationship_id": rel["id"], "report_revision": rep["current_revision"]},
    )
    assert g2.status_code == 201
    assert len(buyer_c.get("/api/reports/buyer/feed").json()) == 1
    owner_c.patch(
        f"/api/orgs/buyer-relationships/{rel['id']}",
        headers=_h(owner_c),
        json={"status": "revoked"},
    )
    assert buyer_c.get("/api/reports/buyer/feed").json() == []
    assert buyer_c.get(f"/api/reports/{rep['id']}").status_code == 403

    owner_c.close()
    buyer_c.close()


# ---------------------------------------------------------------------------
# Section 2B: Conflict resolution, bidirectional fuel linking, operator RBAC
# ---------------------------------------------------------------------------


def test_2b_conflict_resolution_bidirectional_fuel_linking_and_operator_rbac(isolated_env):
    owner_c, me = _signup_user(
        isolated_env["app"], email="ops-owner@example.com", full_name="Owner", org_name="Ops Plant"
    )
    fac_id = me["active_facility"]["id"]
    org_id = me["active_org"]["id"]
    period = _create_period(owner_c, fac_id)

    # Create conflicting pair (same key, different qty)
    r1 = owner_c.post(
        "/api/ledger/records",
        headers=_h(owner_c),
        json={
            "facility_id": fac_id,
            "period_id": period["id"],
            "record_kind": "electricity",
            "activity_name": "Grid",
            "issuer": "DISCOM",
            "document_type": "utility_bill",
            "document_number": "C-100",
            "line_number": 1,
            "quantity": 1000,
            "original_unit": "kWh",
        },
    ).json()
    r2 = owner_c.post(
        "/api/ledger/records",
        headers=_h(owner_c),
        json={
            "facility_id": fac_id,
            "period_id": period["id"],
            "record_kind": "electricity",
            "activity_name": "Grid",
            "issuer": "DISCOM",
            "document_type": "utility_bill",
            "document_number": "C-100",
            "line_number": 1,
            "quantity": 1250,
            "original_unit": "kWh",
        },
    ).json()
    assert r2["duplicate_status"] == "conflict"
    r1_now = owner_c.get(f"/api/ledger/records/{r1['id']}").json()
    assert r1_now["duplicate_status"] == "conflict"

    # Resolve conflict with corrected quantity & unit (1.5 MWh -> 1500 kWh)
    resolved = owner_c.post(
        f"/api/ledger/records/{r1_now['id']}/resolve",
        headers=_h(owner_c),
        json={
            "resolution": "resolve_conflict_with_quantity",
            "target_record_id": r2["id"],
            "preferred_quantity": 1.5,
            "preferred_unit": "MWh",
            "version": r1_now["version"],
            "reason": "Verified meter reading",
        },
    )
    assert resolved.status_code == 200, resolved.text
    res_data = resolved.json()
    assert res_data["quantity"] == 1.5
    assert res_data["normalised_quantity"] == 1500.0
    assert res_data["normalised_unit"] == "kWh"
    assert res_data["duplicate_status"] == "unique"
    r2_after = owner_c.get(f"/api/ledger/records/{r2['id']}").json()
    assert r2_after["duplicate_status"] == "excluded"

    # Reversed fuel linking: trigger from fuel_purchase -> fuel_consumption
    fp = owner_c.post(
        "/api/ledger/records",
        headers=_h(owner_c),
        json={
            "facility_id": fac_id,
            "period_id": period["id"],
            "record_kind": "fuel_purchase",
            "activity_name": "Diesel Purchase",
            "fuel_or_material_type": "diesel",
            "document_number": "FP-1",
            "quantity": 500,
            "original_unit": "L",
        },
    ).json()
    fc = owner_c.post(
        "/api/ledger/records",
        headers=_h(owner_c),
        json={
            "facility_id": fac_id,
            "period_id": period["id"],
            "record_kind": "fuel_consumption",
            "activity_name": "Diesel Consumed",
            "fuel_or_material_type": "diesel",
            "document_number": "FC-1",
            "quantity": 400,
            "original_unit": "L",
        },
    ).json()
    link_rev = owner_c.post(
        f"/api/ledger/records/{fp['id']}/resolve",
        headers=_h(owner_c),
        json={
            "resolution": "link_consumption_to_purchase",
            "target_record_id": fc["id"],
            "version": fp["version"],
        },
    )
    assert link_rev.status_code == 200, link_rev.text
    fc_after = owner_c.get(f"/api/ledger/records/{fc['id']}").json()
    assert fc_after["linked_purchase_record_id"] == fp["id"]

    # Invalid kind link combination must return 400
    bad_link = owner_c.post(
        f"/api/ledger/records/{fp['id']}/resolve",
        headers=_h(owner_c),
        json={
            "resolution": "link_consumption_to_purchase",
            "target_record_id": res_data["id"],
            "version": link_rev.json()["version"],
        },
    )
    assert bad_link.status_code == 400

    # Operator RBAC: operator cannot approve records, factors, or reports
    inv = owner_c.post(
        "/api/orgs/invitations",
        headers=_h(owner_c),
        json={"email_hint": "op@example.com", "role": "operator", "facility_ids": [fac_id]},
    ).json()
    op_c, _ = _signup_user(isolated_env["app"], email="op@example.com", full_name="Op", org_name="Op Own")
    op_c.post("/api/orgs/invitations/accept", headers=_h(op_c), json={"token": inv["token_once"]})
    op_c.post("/api/auth/switch-context", headers=_h(op_c), json={"org_id": org_id, "facility_id": fac_id})

    fc_cur = op_c.get(f"/api/ledger/records/{fc['id']}").json()
    assert (
        op_c.patch(
            f"/api/ledger/records/{fc['id']}",
            headers=_h(op_c),
            json={"review_status": "approved", "version": fc_cur["version"]},
        ).status_code
        == 403
    )
    assert (
        op_c.post(
            f"/api/ledger/records/{fc['id']}/resolve",
            headers=_h(op_c),
            json={"resolution": "mark_approved", "version": fc_cur["version"]},
        ).status_code
        == 403
    )
    assert op_c.get("/api/planning/options").status_code == 403
    owner_c.close()
    op_c.close()


# ---------------------------------------------------------------------------
# Section 2C: csv_stage preservation, commit-time dup recheck, Tally rupee-only guard
# ---------------------------------------------------------------------------


def test_2c_csv_stage_preservation_server_dup_recheck_and_tally_rupee_guard(isolated_env):
    c, me = _signup_user(
        isolated_env["app"], email="imp@example.com", full_name="Importer", org_name="Import Works"
    )
    fac_id = me["active_facility"]["id"]
    period = _create_period(c, fac_id)

    # csv_stage preserving electricity + fuel + material + waste
    stage_commit = c.post(
        "/api/ledger/import/csv/commit",
        headers=_h(c),
        json={
            "mode": "csv_stage",
            "facility_id": fac_id,
            "period_id": period["id"],
            "filename": "stage_all.csv",
            "rows": [
                {
                    "stage_id": "STG-1",
                    "stage_name": "Furnace Line",
                    "electricity_kwh": "1200",
                    "fuel_type": "diesel",
                    "fuel_consumption_amount": "100",
                    "fuel_unit": "L",
                    "material_name": "steel",
                    "material_amount_kg": "250",
                    "waste_name": "slag",
                    "waste_amount_kg": "40",
                    "treatment_method": "recycled_offsite",
                }
            ],
        },
    )
    assert stage_commit.status_code == 201, stage_commit.text
    assert stage_commit.json()["imported_count"] == 4
    recs = c.get(f"/api/ledger/records?facility_id={fac_id}&period_id={period['id']}").json()
    kinds = sorted(r["record_kind"] for r in recs)
    assert kinds == ["electricity", "fuel_consumption", "material_purchase", "waste"]

    # Commit-time duplicate recheck ignores tampered client duplicate_status='unique'
    dup_commit = c.post(
        "/api/ledger/import/csv/commit",
        headers=_h(c),
        json={
            "mode": "csv_ledger",
            "facility_id": fac_id,
            "period_id": period["id"],
            "filename": "dup.csv",
            "skip_duplicates": False,
            "rows": [
                {
                    "record_kind": "electricity",
                    "activity_name": "Furnace Line - Electricity",
                    "document_type": "process_stage",
                    "document_number": "STG-1",
                    "line_number": 1,
                    "quantity": "1200",
                    "unit": "kWh",
                    "duplicate_status": "unique",
                }
            ],
        },
    )
    assert dup_commit.status_code == 201, dup_commit.text
    assert dup_commit.json()["duplicate_count"] == 1

    # CSV export includes round-trip headers
    exp = c.get(f"/api/ledger/export/csv?facility_id={fac_id}&period_id={period['id']}")
    assert exp.status_code == 200
    header = exp.text.splitlines()[0]
    for col in ("period", "fuel_or_material_type", "treatment_method", "document_number", "line_number"):
        assert col in header

    # Tally XML rupee-only voucher keeps quantity=None and needs_physical_quantity=True
    xml_bytes = b"""<?xml version="1.0"?>
    <ENVELOPE><BODY><DATA><TALLYMESSAGE>
      <VOUCHER VCHTYPE="Purchase">
        <DATE>20261110</DATE>
        <VOUCHERNUMBER>TP-99</VOUCHERNUMBER>
        <PARTYLEDGERNAME>Discom Ltd</PARTYLEDGERNAME>
        <ALLLEDGERENTRIES.LIST>
          <LEDGERNAME>Electricity Expense</LEDGERNAME>
          <AMOUNT>-25000.00</AMOUNT>
        </ALLLEDGERENTRIES.LIST>
      </VOUCHER>
    </TALLYMESSAGE></DATA></BODY></ENVELOPE>"""
    tp = c.post(
        "/api/ledger/import/tally/preview",
        headers=_h(c),
        files={"file": ("tally.xml", io.BytesIO(xml_bytes), "application/xml")},
        data={"facility_id": fac_id, "period_id": period["id"]},
    )
    assert tp.status_code == 200, tp.text
    trow = tp.json()["rows"][0]
    assert trow["amount_inr"] is not None
    assert trow["normalised_quantity"] is None
    assert trow["needs_physical_quantity"] is True

    # Commit Tally rupee-only row -> never fabricates physical quantity from rupees
    tc = c.post(
        "/api/ledger/import/tally/commit",
        headers=_h(c),
        json={
            "facility_id": fac_id,
            "period_id": period["id"],
            "filename": "tally.xml",
            "source_format": "tallyprime_xml",
            "rows": [trow],
        },
    )
    assert tc.status_code == 201, tc.text
    all_recs = c.get(f"/api/ledger/records?facility_id={fac_id}&period_id={period['id']}").json()
    tp_rec = next(r for r in all_recs if r["document_number"] == "TP-99")
    assert tp_rec["quantity"] is None
    assert tp_rec["amount_inr"] == 25000.0

    # Tally CSV rupee-only row -> same guard
    csv_bytes = b"Date,Voucher Number,Party Name,Ledger,Amount\n2026-11-11,TC-1,FuelCo,Diesel Charges,18000\n"
    tcp = c.post(
        "/api/ledger/import/tally/preview",
        headers=_h(c),
        files={"file": ("tally.csv", io.BytesIO(csv_bytes), "text/csv")},
        data={"facility_id": fac_id, "period_id": period["id"]},
    )
    assert tcp.status_code == 200, tcp.text
    assert tcp.json()["rows"][0]["normalised_quantity"] is None
    assert tcp.json()["rows"][0]["needs_physical_quantity"] is True
    c.close()


# ---------------------------------------------------------------------------
# Section 2D: Factor registry counts, draft shadowing, real org unverified block
# ---------------------------------------------------------------------------


def test_2d_factor_import_counts_draft_cannot_shadow_and_unverified_blocked(isolated_env):
    c, me = _signup_user(
        isolated_env["app"], email="fac@example.com", full_name="Fac Owner", org_name="Factor Works"
    )
    fac_id = me["active_facility"]["id"]
    period = _create_period(c, fac_id)

    # Import returns both created_count and imported_count
    imp = c.post(
        "/api/factors/import",
        headers=_h(c),
        json={
            "factors": [
                {
                    "code": "grid_real",
                    "activity": "electricity",
                    "scope": 2,
                    "category": "electricity",
                    "unit": "kWh",
                    "year": 2026,
                    "value": 0.60,
                    "version_tag": "Approved-v1",
                    "is_illustrative": False,
                },
                {
                    "code": "ill_fuel",
                    "activity": "diesel",
                    "scope": 1,
                    "category": "fuel",
                    "unit": "L",
                    "year": 2026,
                    "value": 2.60,
                    "version_tag": "Illust-v1",
                    "is_illustrative": True,
                },
            ]
        },
    )
    assert imp.status_code == 201, imp.text
    assert imp.json()["created_count"] == 2
    assert imp.json()["imported_count"] == 2

    # Invalid unit rejected
    bad_unit = c.post(
        "/api/factors/",
        headers=_h(c),
        json={
            "code": "bad_u",
            "activity": "electricity",
            "scope": 2,
            "category": "electricity",
            "unit": "widgets_per_fortnight",
            "year": 2026,
            "value": 1.0,
            "version_tag": "Bad-v1",
        },
    )
    assert bad_unit.status_code == 400

    # Approve grid_real (0.60), then add a draft version (9.99) -> draft MUST NOT shadow approved!
    grid_id = next(f["id"] for f in imp.json()["factors"] if f["code"] == "grid_real")
    ill_id = next(f["id"] for f in imp.json()["factors"] if f["code"] == "ill_fuel")
    c.patch(f"/api/factors/{grid_id}/review", headers=_h(c), json={"review_status": "approved"})
    c.post(
        "/api/factors/",
        headers=_h(c),
        json={
            "code": "grid_real",
            "activity": "electricity",
            "scope": 2,
            "category": "electricity",
            "unit": "kWh",
            "year": 2026,
            "value": 9.99,
            "version_tag": "Draft-Shadow-v2",
        },
    )

    elec = c.post(
        "/api/ledger/records",
        headers=_h(c),
        json={
            "facility_id": fac_id,
            "period_id": period["id"],
            "record_kind": "electricity",
            "activity_name": "Grid",
            "fuel_or_material_type": "electricity",
            "document_number": "G-1",
            "quantity": 1000,
            "original_unit": "kWh",
        },
    ).json()
    _approve_record(c, elec)
    calc = c.get(f"/api/ledger/calculate?facility_id={fac_id}&period_id={period['id']}").json()
    # Uses approved 0.60, NEVER draft 9.99!
    assert calc["total_tco2e"] == 0.6

    # Real org rejects illustrative factors when finalizing report!
    c.patch(f"/api/factors/{ill_id}/review", headers=_h(c), json={"review_status": "approved"})
    diesel = c.post(
        "/api/ledger/records",
        headers=_h(c),
        json={
            "facility_id": fac_id,
            "period_id": period["id"],
            "record_kind": "fuel_consumption",
            "activity_name": "Diesel",
            "fuel_or_material_type": "diesel",
            "document_number": "D-1",
            "quantity": 100,
            "original_unit": "L",
        },
    ).json()
    _approve_record(c, diesel)
    calc2 = c.get(f"/api/ledger/calculate?facility_id={fac_id}&period_id={period['id']}").json()
    # Defense-in-depth #1: non-demo engine refuses illustrative factor even if approved in DB
    assert calc2["is_partial"] is True
    assert len(calc2["missing_factors"]) == 1
    rep = c.post(
        "/api/reports/",
        headers=_h(c),
        json={
            "facility_id": fac_id,
            "period_id": period["id"],
            "title": "Blocked Illustrative Report",
            "report_type": "buyer_report",
            "calculation_snapshot_id": calc2["snapshot_id"],
        },
    ).json()
    tr = c.post(
        f"/api/reports/{rep['id']}/transition",
        headers=_h(c),
        json={"target_status": "ready_for_approval", "version": rep["version"]},
    )
    assert tr.status_code == 409, tr.text
    assert "missing emission factor" in tr.text.lower()

    # Defense-in-depth #2: even if a snapshot records an illustrative/unverified factor directly,
    # reports.py rejects transition on non-demo orgs with explicit illustrative/unverified error.
    from app.db.models import CalculationSnapshot
    db = SessionLocal()
    try:
        snap_row = db.get(CalculationSnapshot, calc2["snapshot_id"])
        snap_row.missing_factor_items_json = []
        snap_row.unresolved_count = 0
        snap_row.is_partial = False
        snap_row.factor_versions_used_json = [
            {"code": "ill_fuel", "version_tag": "Illust-v1", "is_illustrative": True, "review_status": "illustrative_demo"}
        ]
        db.commit()
    finally:
        db.close()
    tr2 = c.post(
        f"/api/reports/{rep['id']}/transition",
        headers=_h(c),
        json={"target_status": "ready_for_approval", "version": rep["version"]},
    )
    assert tr2.status_code == 409, tr2.text
    assert "illustrative" in tr2.text.lower() or "unverified" in tr2.text.lower()

    # Published reference factors listed with tier='published_reference' & review_status='reference_unverified'
    listed = c.get("/api/factors/").json()
    pub_refs = [f for f in listed if f.get("tier") == "published_reference"]
    assert len(pub_refs) >= 1
    assert all(f["review_status"] == "reference_unverified" for f in pub_refs)
    c.close()


# ---------------------------------------------------------------------------
# Section 2F: Report invalidation across ALL 3 states (ready_for_approval, approved, shared)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("start_status", ["ready_for_approval", "approved", "shared"])
def test_2f_report_invalidation_on_edit_create_delete_import_and_doc_confirm(isolated_env, start_status: str):
    def _build_period_with_report():
        c, me = _signup_user(
            isolated_env["app"],
            email=f"inv-{start_status}-{datetime.now(timezone.utc).timestamp()}@example.com",
            full_name="Rep Owner",
            org_name=f"Rep Works {start_status}",
        )
        fac_id = me["active_facility"]["id"]
        period = _create_period(c, fac_id)
        _create_and_approve_factor(
            c, code="rf_e", activity="electricity", scope=2, category="electricity", unit="kWh", value=0.60
        )
        rec = c.post(
            "/api/ledger/records",
            headers=_h(c),
            json={
                "facility_id": fac_id,
                "period_id": period["id"],
                "record_kind": "electricity",
                "activity_name": "Grid",
                "fuel_or_material_type": "electricity",
                "issuer": "DISCOM",
                "document_type": "utility_bill",
                "document_number": "R-1",
                "line_number": 1,
                "quantity": 1000,
                "original_unit": "kWh",
            },
        ).json()
        rec = _approve_record(c, rec)
        snap = c.get(f"/api/ledger/calculate?facility_id={fac_id}&period_id={period['id']}").json()["snapshot_id"]
        rep = c.post(
            "/api/reports/",
            headers=_h(c),
            json={
                "facility_id": fac_id,
                "period_id": period["id"],
                "title": f"Report {start_status}",
                "report_type": "buyer_report",
                "calculation_snapshot_id": snap,
            },
        ).json()
        chain = {
            "ready_for_approval": ["ready_for_approval"],
            "approved": ["ready_for_approval", "approved"],
            "shared": ["ready_for_approval", "approved", "shared"],
        }[start_status]
        for st in chain:
            rep = c.post(
                f"/api/reports/{rep['id']}/transition",
                headers=_h(c),
                json={"target_status": st, "version": rep["version"]},
            ).json()
        assert rep["status"] == start_status
        return c, fac_id, period, rec, rep

    # 1. Material edit invalidates report
    c1, fac1, per1, rec1, rep1 = _build_period_with_report()
    ed = c1.patch(
        f"/api/ledger/records/{rec1['id']}",
        headers=_h(c1),
        json={"quantity": 1500, "version": rec1["version"]},
    )
    assert ed.status_code == 200
    assert rep1["id"] in ed.json()["invalidated_report_ids"]
    r1_after = c1.get(f"/api/reports/{rep1['id']}").json()
    assert r1_after["status"] == "review_required"
    assert r1_after["invalidated_reason"]
    c1.close()

    # 2. Material create invalidates report
    c2, fac2, per2, _rec2, rep2 = _build_period_with_report()
    cr = c2.post(
        "/api/ledger/records",
        headers=_h(c2),
        json={
            "facility_id": fac2,
            "period_id": per2["id"],
            "record_kind": "electricity",
            "activity_name": "Extra Grid",
            "document_number": "R-2",
            "quantity": 200,
            "original_unit": "kWh",
        },
    )
    assert cr.status_code == 201
    assert rep2["id"] in cr.json()["invalidated_report_ids"]
    assert c2.get(f"/api/reports/{rep2['id']}").json()["status"] == "review_required"
    c2.close()

    # 3. Delete/exclude invalidates report
    c3, fac3, per3, rec3, rep3 = _build_period_with_report()
    dl = c3.delete(f"/api/ledger/records/{rec3['id']}", headers=_h(c3))
    assert dl.status_code == 200
    assert rep3["id"] in dl.json()["invalidated_report_ids"]
    assert c3.get(f"/api/reports/{rep3['id']}").json()["status"] == "review_required"
    c3.close()

    # 4. CSV import invalidates report
    c4, fac4, per4, _rec4, rep4 = _build_period_with_report()
    ci = c4.post(
        "/api/ledger/import/csv/commit",
        headers=_h(c4),
        json={
            "mode": "csv_ledger",
            "facility_id": fac4,
            "period_id": per4["id"],
            "rows": [
                {
                    "record_kind": "electricity",
                    "activity_name": "CSV Elec",
                    "document_number": "CSV-1",
                    "quantity": "100",
                    "unit": "kWh",
                }
            ],
        },
    )
    assert ci.status_code == 201
    assert rep4["id"] in ci.json()["invalidated_report_ids"]
    assert c4.get(f"/api/reports/{rep4['id']}").json()["status"] == "review_required"
    c4.close()

    # 5. Document confirmation invalidates report
    c5, fac5, per5, _rec5, rep5 = _build_period_with_report()
    up = c5.post(
        "/api/documents/upload",
        headers=_h(c5),
        files={"file": ("bill.txt", io.BytesIO(b"Electricity Bill 500 kWh"), "text/plain")},
        data={"facility_id": fac5, "period_id": per5["id"], "consent_mode": "local_only"},
    )
    assert up.status_code == 201, up.text
    conf = c5.post(
        f"/api/documents/{up.json()['id']}/confirm",
        headers=_h(c5),
        json={
            "facility_id": fac5,
            "period_id": per5["id"],
            "items": [
                {
                    "record_kind": "electricity",
                    "activity_name": "Bill Elec",
                    "document_number": "DOC-1",
                    "quantity": 500,
                    "original_unit": "kWh",
                }
            ],
        },
    )
    assert conf.status_code == 201, conf.text
    assert c5.get(f"/api/reports/{rep5['id']}").json()["status"] == "review_required"
    c5.close()


# ---------------------------------------------------------------------------
# End-to-End API Workflow Smoke (clean real workspace, bill local extract, forecast, HI chat, manual mode)
# ---------------------------------------------------------------------------


def test_clean_onboarding_bill_local_extract_forecast_and_hindi_manual_chat(isolated_env):
    c, me = _signup_user(
        isolated_env["app"],
        email="clean@example.com",
        full_name="Clean Owner",
        org_name="Clean Real MSME",
        facility_name="Unit 1",
        preferred_language="hi",
    )
    fac_id = me["active_facility"]["id"]
    # New real user starts completely clean (zero fake records, tariff, or budget!)
    assert me["active_org"]["is_demo_sandbox"] is False
    assert me["active_org"]["electricity_tariff_inr"] is None
    assert me["active_org"]["available_budget_inr"] is None
    assert c.get("/api/ledger/records").json() == []
    assert c.get("/api/planning/options").json() == []

    p1 = _create_period(c, fac_id, "Oct 2026", "2026-10-01", "2026-10-31", 100.0, "units")
    p2 = _create_period(c, fac_id, "Nov 2026", "2026-11-01", "2026-11-30", 120.0, "units")
    _create_and_approve_factor(
        c, code="e_clean", activity="electricity", scope=2, category="electricity", unit="kWh", value=0.60
    )

    # Bill upload + local_only extraction without AI keys
    bill_txt = (
        "STATE ELECTRICITY BOARD\n"
        "Consumer Name: Clean Real MSME\n"
        "Active Energy Consumption (kWh): 2,000\n"
        "Total Current Bill Amount: Rs. 18,000.00\n"
    ).encode("utf-8")
    up = c.post(
        "/api/documents/upload",
        headers=_h(c),
        files={"file": ("oct_bill.txt", io.BytesIO(bill_txt), "text/plain")},
        data={"facility_id": fac_id, "period_id": p1["id"], "consent_mode": "local_only"},
    )
    assert up.status_code == 201, up.text
    ex = c.post(
        f"/api/documents/{up.json()['id']}/extract",
        headers=_h(c),
        json={"consent_mode": "local_only"},
    )
    assert ex.status_code == 200, ex.text
    raw_ex = ex.json()["raw_extraction"]
    assert raw_ex["fields"]["active_energy_kwh"]["value"] == 2000.0
    assert ex.json()["extraction_status"] == "plain_text_local_rules"
    assert ex.json()["extraction_provider"] in ("local_parser", "local_only", "local", "none", None)

    # Seed two periods -> forecast & decomposition
    for per, kwh in ((p1, 1000), (p2, 1200)):
        c.post(
            "/api/ledger/records",
            headers=_h(c),
            json={
                "facility_id": fac_id,
                "period_id": per["id"],
                "record_kind": "electricity",
                "activity_name": "Grid",
                "fuel_or_material_type": "electricity",
                "document_number": f"B-{per['label']}",
                "quantity": kwh,
                "original_unit": "kWh",
            },
        )
        assert c.get(f"/api/ledger/calculate?facility_id={fac_id}&period_id={per['id']}&persist=true").status_code == 200

    fc = c.get(f"/api/planning/forecasts?facility_id={fac_id}&horizon_months=3")
    assert fc.status_code == 200, fc.text
    assert len(fc.json()["history"]) >= 2

    # Manual mode status & Hindi chat without AI keys
    st = c.get("/api/chat/status")
    assert st.status_code == 200
    assert st.json()["status"] == "manual_mode"

    hi_chat = c.post(
        "/api/chat",
        headers=_h(c),
        json={"messages": [{"role": "user", "content": "रिपोर्ट स्थिति बताएं"}], "language": "hi"},
    )
    assert hi_chat.status_code == 200, hi_chat.text
    assert hi_chat.json()["engine"] == "manual_mode"
    assert hi_chat.json()["language"] == "hi"
    c.close()


# ---------------------------------------------------------------------------
# Playwright QA Bug Regression Tests (BUG-QA-3, BUG-QA-4, BUG-QA-6)
# ---------------------------------------------------------------------------


def test_playwright_qa_backend_regressions(isolated_env):
    c, me = _signup_user(
        isolated_env["app"],
        email="qa-reg@example.com",
        full_name="QA Owner",
        org_name="QA Regression Works",
    )
    fac_id = me["active_facility"]["id"]

    # BUG-QA-3: ratio notation normalizes to bare activity unit without altering numeric value
    r_ok = c.post(
        "/api/factors/",
        headers=_h(c),
        json={
            "code": "ratio_grid",
            "activity": "electricity",
            "scope": 2,
            "category": "electricity",
            "unit": "kg CO2e / kWh",
            "year": 2026,
            "value": 0.675,
            "version_tag": "Ratio-v1",
        },
    )
    assert r_ok.status_code == 201, r_ok.text
    assert r_ok.json()["unit"] == "kWh"
    assert r_ok.json()["value"] == 0.675

    r_ok_co2 = c.post(
        "/api/factors/",
        headers=_h(c),
        json={
            "code": "ratio_diesel",
            "activity": "diesel",
            "scope": 1,
            "category": "fuel",
            "unit": "kg CO₂e/L",
            "year": 2026,
            "value": 2.66,
            "version_tag": "Ratio-v2",
        },
    )
    assert r_ok_co2.status_code == 201, r_ok_co2.text
    assert r_ok_co2.json()["unit"] == "L"
    assert r_ok_co2.json()["value"] == 2.66

    for bad_unit in ("tCO2e/kWh", "g CO2e/kWh", "kg CO2e/bananas", "kg CO2e/", "foo/bar"):
        r_bad = c.post(
            "/api/factors/",
            headers=_h(c),
            json={
                "code": f"bad_{abs(hash(bad_unit)) % 10000}",
                "activity": "electricity",
                "scope": 2,
                "category": "electricity",
                "unit": bad_unit,
                "year": 2026,
                "value": 1.0,
                "version_tag": "Bad-Ratio",
            },
        )
        assert r_bad.status_code == 400, f"Expected 400 for {bad_unit}, got {r_bad.status_code}: {r_bad.text}"

    # BUG-QA-4: numeric irr_pct alongside irr_status='ok', and no raw option UUID in explanations
    opt_res = c.post(
        "/api/planning/options",
        headers=_h(c),
        json={
            "facility_id": fac_id,
            "name": "Motor Control Drive",
            "category": "custom",
            "upfront_cost_inr": 9600,
            "annual_extra_cost_inr": 960,
            "monthly_kwh_saved": 60,
            "lifetime_years": 5,
            "discount_rate": 0.10,
        },
    )
    assert opt_res.status_code == 201, opt_res.text
    opt_id = opt_res.json()["id"]
    eval_res = c.post(
        "/api/planning/optimize",
        headers=_h(c),
        json={
            "facility_id": fac_id,
            "budget_inr": 20000,
            "electricity_tariff_inr_per_kwh": 8.0,
            "electricity_factor_kg_per_kwh": 0.675,
            "lifetime_years": 5,
        },
    )
    assert eval_res.status_code == 200, eval_res.text
    opt_out = eval_res.json()["all_options"][0]
    assert opt_out["irr_status"] == "ok"
    # Verify 5-year IRR satisfies NPV=0: -9600 + 4800 * sum((1+r)^-t, t=1..5) = 0 -> ~41.04%
    assert opt_out["irr_pct"] == pytest.approx(41.04, abs=0.05)
    assert opt_id not in opt_out["explanation_en"]
    assert opt_id not in opt_out["explanation_hi"]

    # Also verify 10-year IRR (~49.08%) matches NPV=0
    eval_10 = c.post(
        "/api/planning/optimize",
        headers=_h(c),
        json={
            "facility_id": fac_id,
            "budget_inr": 20000,
            "electricity_tariff_inr_per_kwh": 8.0,
            "electricity_factor_kg_per_kwh": 0.675,
            "lifetime_years": 10,
        },
    )
    assert eval_10.status_code == 200, eval_10.text
    assert eval_10.json()["all_options"][0]["irr_pct"] == pytest.approx(49.08, abs=0.05)

    # BUG-QA-6: local bill extractor strips leading 'Utility:' prefix and captures 'Bill No:'
    bill_bytes = (
        "Utility: State Power Distribution Ltd\n"
        "Bill No: EB-2026-1001\n"
        "Active Energy Consumption (kWh): 2,000\n"
        "Total Current Bill Amount: Rs. 18,000.00\n"
    ).encode("utf-8")
    up = c.post(
        "/api/documents/upload",
        headers=_h(c),
        files={"file": ("bill_sample.txt", io.BytesIO(bill_bytes), "text/plain")},
        data={"facility_id": fac_id, "consent_mode": "local_only"},
    )
    assert up.status_code == 201, up.text
    ex = c.post(
        f"/api/documents/{up.json()['id']}/extract",
        headers=_h(c),
        json={"consent_mode": "local_only"},
    )
    assert ex.status_code == 200, ex.text
    fields = ex.json()["raw_extraction"]["fields"]
    assert fields["issuer"]["value"] == "State Power Distribution Ltd"
    assert fields["invoice_or_account_number"]["value"] == "EB-2026-1001"
    assert fields["active_energy_kwh"]["value"] == 2000.0
    c.close()
