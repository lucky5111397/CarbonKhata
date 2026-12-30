"""Phase 1 end-to-end acceptance tests for CarbonKhata (AT#1–AT#4, Task B, Task C).

Strict isolation invariants:
- Uses an isolated temporary SQLite DB (migrated via Alembic ``upgrade head``) and
  temporary ``PRIVATE_STORAGE_DIR`` per test.
- Never touches ``backend/.data/carbonkhata.db``, ``backend/.data/private_uploads``,
  or ``.env`` files.
- Monkeypatches ``load_dotenv`` out and sets AI keys to ``" "`` BEFORE importing
  ``app.main`` so zero external AI calls can ever happen.
- Pure-Python independent math and exhaustive enumeration cross-checks verify exact
  correctness rather than mirroring implementation logic.
"""

from __future__ import annotations

import itertools
from datetime import date
from decimal import Decimal, localcontext
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import pytest
from alembic import command
from alembic.config import Config as AlembicConfig
from fastapi.testclient import TestClient
from sqlalchemy import select

BACKEND_DIR = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Isolated environment harness (load_dotenv disabled BEFORE importing app.main)
# ---------------------------------------------------------------------------


@pytest.fixture()
def phase1_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = (tmp_path / "phase1_acceptance.db").resolve()
    storage_dir = (tmp_path / "private_uploads").resolve()
    storage_dir.mkdir(parents=True, exist_ok=True)
    db_url = f"sqlite:///{db_file.as_posix()}"

    # Guard against live .env loading before importing app.config / app.main.
    monkeypatch.setattr("dotenv.load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_MODE", "sqlite_dev")
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("PRIVATE_STORAGE_DIR", str(storage_dir))
    monkeypatch.setenv("COOKIE_SECURE", "false")
    monkeypatch.setenv("SESSION_SECRET", "phase1-qa-ephemeral-secret-key-not-for-prod-98765")
    monkeypatch.setenv("AMD_TOKENLAB_API_KEY", " ")
    monkeypatch.setenv("GEMINI_API_KEY", " ")
    monkeypatch.setenv("AMD_TOKENLAB_BASE_URL", "https://api.tokenlab.amd.com/v1")
    monkeypatch.setenv("TALLY_CONNECTOR_URL", "")

    import app.config as app_config

    monkeypatch.setattr(app_config, "load_dotenv", lambda *args, **kwargs: False)
    app_config.reset_settings_cache()

    from app.services.ai_provider import reset_provider_state

    reset_provider_state()

    settings = app_config.get_settings()
    assert not settings.is_amd_configured
    assert not settings.is_gemini_configured
    assert Path(settings.private_storage_dir).resolve() == storage_dir

    # Migrate isolated temp SQLite DB with real Alembic migrations (0001 -> 0002 head).
    alembic_cfg = AlembicConfig(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "head")

    from app.db.session import SessionLocal, configure_engine, dispose_engine

    configure_engine(db_url)
    from app.main import app

    client = TestClient(app)
    try:
        yield {
            "client": client,
            "app": app,
            "db_file": db_file,
            "db_url": db_url,
            "storage_dir": storage_dir,
            "SessionLocal": SessionLocal,
        }
    finally:
        client.close()
        dispose_engine()
        app_config.reset_settings_cache()
        reset_provider_state()


def _csrf(client: TestClient) -> str:
    r = client.get("/api/auth/csrf")
    assert r.status_code == 200, r.text
    return r.json()["csrf_token"]


def _h(c: TestClient) -> Dict[str, str]:
    token = c.cookies.get("ck_csrf") or _csrf(c)
    return {"X-CSRF-Token": token}


def _signup_user(
    app,
    *,
    email: str,
    full_name: str,
    org_name: str,
    facility_name: str = "Unit A",
    password: str = "StrongPass!2026",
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
            "preferred_language": "en",
        },
    )
    assert r.status_code == 201, r.text
    return c, r.json()


def _create_period(
    c: TestClient,
    facility_id: str,
    *,
    label: str,
    start_date: str,
    end_date: str,
    production_quantity: Optional[float] = 1000.0,
    production_unit: Optional[str] = "kg",
    revenue_inr: Optional[float] = None,
    boundary_note: Optional[str] = None,
    product_mix_note: Optional[str] = None,
) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "facility_id": facility_id,
        "label": label,
        "start_date": start_date,
        "end_date": end_date,
        "production_quantity": production_quantity,
        "production_unit": production_unit,
    }
    if revenue_inr is not None:
        payload["revenue_inr"] = revenue_inr
    if boundary_note is not None:
        payload["boundary_note"] = boundary_note
    if product_mix_note is not None:
        payload["product_mix_note"] = product_mix_note
    r = c.post("/api/orgs/periods", headers=_h(c), json=payload)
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
    version_tag: str = "Test v1",
    verification_state: str = "verified_primary",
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
            "ghg_basis": f"kg CO2e / {unit}",
            "publication": "QA Fixture",
            "source_citation": f"Synthetic QA test factor for {activity}.",
            "version_tag": version_tag,
            "verification_state": verification_state,
            "is_illustrative": False,
        },
    )
    assert r.status_code == 201, r.text
    fid = r.json()["id"]
    rev = c.patch(
        f"/api/factors/{fid}/review",
        headers=_h(c),
        json={"review_status": "approved"},
    )
    assert rev.status_code == 200, rev.text
    return rev.json()


def _invite_member(
    app,
    owner_c: TestClient,
    *,
    org_id: str,
    email: str,
    role: str,
    facility_ids: Optional[List[str]] = None,
) -> TestClient:
    buyer_rel_id: Optional[str] = None
    if role == "buyer_reviewer":
        rel_r = owner_c.post(
            "/api/orgs/buyer-relationships",
            headers=_h(owner_c),
            json={"buyer_label": "QA Buyer Corp", "buyer_email": email},
        )
        assert rel_r.status_code == 201, rel_r.text
        buyer_rel_id = rel_r.json()["id"]
        app_r = owner_c.patch(
            f"/api/orgs/buyer-relationships/{buyer_rel_id}",
            headers=_h(owner_c),
            json={"status": "approved"},
        )
        assert app_r.status_code == 200, app_r.text

    inv_body: Dict[str, Any] = {
        "email_hint": email,
        "role": role,
        "expires_in_hours": 24,
    }
    if buyer_rel_id:
        inv_body["buyer_relationship_id"] = buyer_rel_id
    if facility_ids is not None:
        inv_body["facility_ids"] = facility_ids

    inv_r = owner_c.post("/api/orgs/invitations", headers=_h(owner_c), json=inv_body)
    assert inv_r.status_code == 201, inv_r.text
    token = inv_r.json()["token_once"]

    member_c, _ = _signup_user(
        app,
        email=email,
        full_name=f"QA {role}",
        org_name=f"Org for {role}",
    )
    acc = member_c.post("/api/orgs/invitations/accept", headers=_h(member_c), json={"token": token})
    assert acc.status_code == 200, acc.text
    sw = member_c.post("/api/auth/switch-context", headers=_h(member_c), json={"org_id": org_id})
    assert sw.status_code == 200, sw.text
    assert sw.json()["role"] == role
    return member_c


def _approve_record(c: TestClient, record: Dict[str, Any]) -> Dict[str, Any]:
    r = c.post(
        f"/api/ledger/records/{record['id']}/resolve",
        headers=_h(c),
        json={"resolution": "mark_approved", "version": record["version"], "reason": "QA approve"},
    )
    assert r.status_code == 200, r.text
    return r.json()


def _create_record(
    c: TestClient,
    *,
    facility_id: str,
    period_id: str,
    record_kind: str,
    activity_name: str,
    fuel_or_material_type: str,
    quantity: Optional[float],
    original_unit: Optional[str],
    issuer: str = "QA Vendor",
    document_type: str = "invoice",
    document_number: Optional[str] = None,
    line_number: int = 1,
    issue_date: Optional[str] = "2026-11-10",
    amount_inr: Optional[float] = None,
    entry_method: str = "manual",
    estimation_status: str = "measured",
    review_status: str = "draft",
) -> Dict[str, Any]:
    body: Dict[str, Any] = {
        "facility_id": facility_id,
        "period_id": period_id,
        "record_kind": record_kind,
        "activity_name": activity_name,
        "fuel_or_material_type": fuel_or_material_type,
        "quantity": quantity,
        "original_unit": original_unit,
        "issuer": issuer,
        "document_type": document_type,
        "document_number": document_number,
        "line_number": line_number,
        "issue_date": issue_date,
        "amount_inr": amount_inr,
        "entry_method": entry_method,
        "estimation_status": estimation_status,
        "review_status": review_status,
    }
    r = c.post("/api/ledger/records", headers=_h(c), json=body)
    assert r.status_code == 201, r.text
    return r.json()


# ---------------------------------------------------------------------------
# AT#1: Ledger math, duplicate protection, intensity precision, bill extraction
# ---------------------------------------------------------------------------


def test_at1_ledger_math_duplicate_intensity_and_bill_extraction(phase1_env):
    from app.db.models import ActivityRecord, CalculationSnapshot
    from app.services.bill_extractor import _parse_pages_local_rules

    app = phase1_env["app"]
    owner_c, me = _signup_user(
        app, email="at1@example.com", full_name="AT1 Owner", org_name="AT1 Plant"
    )
    fac_id = me["active_facility"]["id"]

    # Configure exact AT#1 factors
    _create_and_approve_factor(
        owner_c, code="qa_elec", activity="electricity", scope=2, category="electricity", unit="kWh", value=0.60
    )
    _create_and_approve_factor(
        owner_c, code="qa_diesel", activity="diesel", scope=1, category="fuel", unit="L", value=2.50
    )
    _create_and_approve_factor(
        owner_c, code="qa_steel", activity="steel", scope=3, category="material", unit="kg", value=1.60
    )

    period = _create_period(
        owner_c,
        fac_id,
        label="November 2026",
        start_date="2026-11-01",
        end_date="2026-11-30",
        production_quantity=1000.0,
        production_unit="kg",
    )
    pid = period["id"]

    e_rec = _create_record(
        owner_c,
        facility_id=fac_id,
        period_id=pid,
        record_kind="electricity",
        activity_name="Grid Electricity",
        fuel_or_material_type="electricity",
        quantity=1200.0,
        original_unit="kWh",
        issuer="State Discom",
        document_type="electricity_bill",
        document_number="EB-100",
    )
    _approve_record(owner_c, e_rec)
    d_rec = _create_record(
        owner_c,
        facility_id=fac_id,
        period_id=pid,
        record_kind="fuel_consumption",
        activity_name="DG Diesel",
        fuel_or_material_type="diesel",
        quantity=100.0,
        original_unit="L",
        issuer="Fuel Depot",
        document_type="fuel_challan",
        document_number="FC-200",
    )
    _approve_record(owner_c, d_rec)
    mat_orig = _create_record(
        owner_c,
        facility_id=fac_id,
        period_id=pid,
        record_kind="material_purchase",
        activity_name="Steel Coil",
        fuel_or_material_type="steel",
        quantity=250.0,
        original_unit="kg",
        issuer="Acme Steel",
        document_type="material_invoice",
        document_number="INV-ST-001",
        line_number=1,
    )
    assert mat_orig["duplicate_status"] == "unique"
    _approve_record(owner_c, mat_orig)

    # Exact duplicate material invoice MUST NOT double-count
    mat_dup = _create_record(
        owner_c,
        facility_id=fac_id,
        period_id=pid,
        record_kind="material_purchase",
        activity_name="Steel Coil",
        fuel_or_material_type="steel",
        quantity=250.0,
        original_unit="kg",
        issuer="Acme Steel",
        document_type="material_invoice",
        document_number="INV-ST-001",
        line_number=1,
    )
    assert mat_dup["duplicate_status"] == "exact_duplicate"
    assert mat_dup["review_status"] == "excluded"

    calc_r = owner_c.get(
        f"/api/ledger/calculate?facility_id={fac_id}&period_id={pid}&persist=true&finalized=true"
    )
    assert calc_r.status_code == 200, calc_r.text
    calc = calc_r.json()

    # 1200*0.60 + 100*2.50 + 250*1.60 = 720 + 250 + 400 = 1370 kg CO2e = 1.37 tCO2e
    assert Decimal(str(calc["exact_totals"]["scope2_tco2e"])) == Decimal("0.72")
    assert Decimal(str(calc["exact_totals"]["scope1_tco2e"])) == Decimal("0.25")
    assert Decimal(str(calc["exact_totals"]["scope3_tco2e"])) == Decimal("0.40")
    assert Decimal(str(calc["exact_totals"]["total_tco2e"])) == Decimal("1.37")
    assert calc["intensity_kg_per_unit"] == 1.37
    assert Decimal(calc["intensity_kg_per_unit_exact"]) == Decimal("1.37")
    assert Decimal(calc["intensity_per_unit_exact"]) == Decimal("0.00137")
    assert calc["production_unit"] == "kg"
    assert Decimal(str(calc["production_quantity"])) == Decimal("1000")

    with phase1_env["SessionLocal"]() as db:
        snap = db.get(CalculationSnapshot, calc["snapshot_id"])
        assert snap is not None
        assert Decimal(str(snap.total_tco2e)) == Decimal("1.37")
        bd = snap.breakdown_json or {}
        assert bd["intensity_kg_per_unit"] == 1.37
        assert Decimal(bd["intensity_kg_per_unit_exact"]) == Decimal("1.37")
        assert Decimal(bd["intensity_per_unit_exact"]) == Decimal("0.00137")
        assert len(bd["line_lineage"]) >= 3
        calc_lines = [ln for ln in bd["line_lineage"] if isinstance(ln, dict) and ln.get("factor")]
        assert len(calc_lines) == 3
        for ln in calc_lines:
            assert ln["factor"]["verification_state"] != "unverified"
            assert ln["factor"]["verification_state"] == "verified_primary"

    # Bill extraction: Consumer No BEFORE Bill No AND reverse order — zero line-order clobber
    txt_consumer_first = (
        "UPPCL Electricity Supply\n"
        "Consumer No: 9988776655\n"
        "Bill No: EB-2026-1001\n"
        "Bill Date: 2026-11-05\n"
        "Active Energy Consumption: 1200 kWh\n"
        "Total Amount Payable: Rs. 9600\n"
    )
    txt_bill_first = (
        "UPPCL Electricity Supply\n"
        "Bill No: EB-2026-1001\n"
        "Consumer No: 9988776655\n"
        "Bill Date: 2026-11-05\n"
        "Active Energy Consumption: 1200 kWh\n"
        "Total Amount Payable: Rs. 9600\n"
    )
    res1 = _parse_pages_local_rules([(1, txt_consumer_first)], "bill1.txt", "plain_text_local_rules")
    res2 = _parse_pages_local_rules([(1, txt_bill_first)], "bill2.txt", "plain_text_local_rules")
    for res in (res1, res2):
        assert res.fields["account_number"].value == "9988776655"
        assert res.fields["invoice_number"].value == "EB-2026-1001"
        assert res.fields["invoice_or_account_number"].value == "EB-2026-1001"

    # End-to-end document upload -> extract -> confirm with manual clear "" -> None
    up_r = owner_c.post(
        "/api/documents/upload",
        headers=_h(owner_c),
        files={"file": ("eb_bill.txt", txt_consumer_first.encode("utf-8"), "text/plain")},
        data={"facility_id": fac_id, "period_id": pid, "consent_mode": "local_only"},
    )
    assert up_r.status_code == 201, up_r.text
    doc_id = up_r.json()["id"]

    ex_r = owner_c.post(
        f"/api/documents/{doc_id}/extract",
        headers=_h(owner_c),
        json={"consent_mode": "local_only"},
    )
    assert ex_r.status_code == 200, ex_r.text
    raw_fields = ex_r.json()["raw_extraction"]["fields"]
    assert raw_fields["account_number"]["value"] == "9988776655"
    assert raw_fields["invoice_number"]["value"] == "EB-2026-1001"

    conf_r = owner_c.post(
        f"/api/documents/{doc_id}/confirm",
        headers=_h(owner_c),
        json={
            "facility_id": fac_id,
            "period_id": pid,
            "items": [
                {
                    "record_kind": "electricity",
                    "activity_name": "Grid Electricity (cleared bill no)",
                    "fuel_or_material_type": "electricity",
                    "issuer": "UPPCL",
                    "document_type": "electricity_bill",
                    "document_number": "",
                    "line_number": 1,
                    "quantity": 1.5,
                    "original_unit": "MWh",
                }
            ],
        },
    )
    assert conf_r.status_code == 201, conf_r.text
    confirmed = conf_r.json()[0]
    assert confirmed["document_number"] is None
    assert confirmed["entry_method"] == "document_extraction"
    assert confirmed["normalised_quantity"] == 1500.0
    assert confirmed["normalised_unit"] == "kWh"

    with phase1_env["SessionLocal"]() as db:
        rec = db.get(ActivityRecord, confirmed["id"])
        assert rec is not None
        assert rec.document_number is None


# ---------------------------------------------------------------------------
# AT#2: Efficiency comparison, exact bridge reconciliation, edge cases, RBAC
# ---------------------------------------------------------------------------


def test_at2_efficiency_comparison_bridge_edge_cases_and_buyer_rbac(phase1_env):
    from app.services.forecast_service import compare_two_periods

    # Pure Decimal AT#2 check: output 10,000 -> 5,000, emissions 100 -> 70 t
    baseline = {
        "period": "2026-09",
        "facility_id": "fac-1",
        "start_date": "2026-09-01",
        "end_date": "2026-09-30",
        "scope1_tco2e": "0",
        "scope2_tco2e": "100",
        "scope3_tco2e": "0",
        "total_tco2e": "100",
        "production_qty": "10000",
        "production_unit": "kg",
        "revenue_inr": "1000000",
        "line_lineage": [
            {
                "record_kind": "electricity",
                "fuel_or_material_type": "electricity",
                "normalised_quantity": "100000",
                "normalised_unit": "kWh",
                "emissions_tco2e": "100",
                "factor": {"code": "grid", "version_tag": "v1", "value": "1.0", "unit": "kWh"},
            }
        ],
    }
    current = {
        "period": "2026-10",
        "facility_id": "fac-1",
        "start_date": "2026-10-01",
        "end_date": "2026-10-31",
        "scope1_tco2e": "0",
        "scope2_tco2e": "70",
        "scope3_tco2e": "0",
        "total_tco2e": "70",
        "production_qty": "5000",
        "production_unit": "kg",
        "revenue_inr": "600000",
        "line_lineage": [
            {
                "record_kind": "electricity",
                "fuel_or_material_type": "electricity",
                "normalised_quantity": "70000",
                "normalised_unit": "kWh",
                "emissions_tco2e": "70",
                "factor": {"code": "grid", "version_tag": "v1", "value": "1.0", "unit": "kWh"},
            }
        ],
    }
    cmp_res = compare_two_periods(baseline, current, include_revenue=True)
    assert cmp_res["abs_change_t"] == -30.0
    assert cmp_res["abs_change_pct"] == -30.0
    assert cmp_res["output_change_pct"] == -50.0
    assert cmp_res["baseline_intensity_kg"] == 10.0
    assert cmp_res["current_intensity_kg"] == 14.0
    assert cmp_res["intensity_change_pct"] == 40.0
    assert cmp_res["expected_emissions_t"] == 50.0
    assert cmp_res["adjusted_saving_t"] == -20.0
    assert cmp_res["flags"]["falling_total_worsening_efficiency"] is True

    decomp = cmp_res["decomposition"]
    assert decomp["bridge_reconciles"] is True
    exact_d = decomp["exact"]
    bridge_sum = (
        Decimal(exact_d["production_effect_t"])
        + Decimal(exact_d["efficiency_effect_t"])
        + Decimal(exact_d["factor_effect_t"])
        + Decimal(exact_d["unexplained_residual_t"])
    )
    assert bridge_sum == Decimal("-30")

    # Zero output, missing output, incompatible output units
    for bad_cur in (
        {**current, "production_qty": "0"},
        {**current, "production_qty": None},
        {**current, "production_unit": "pieces"},
    ):
        r_bad = compare_two_periods(baseline, bad_cur, include_revenue=False)
        assert r_bad["flags"]["output_comparable"] is False
        assert r_bad["current_intensity_kg"] is None or bad_cur["production_unit"] == "pieces"
        assert r_bad["adjusted_saving_t"] is None
        assert len(r_bad["warning_codes"]) >= 1

    # Incompatible fuel units MUST stay separate (never combined)
    b_fuels = {
        **baseline,
        "line_lineage": [
            {
                "record_kind": "fuel_consumption",
                "fuel_or_material_type": "diesel",
                "normalised_quantity": "100",
                "normalised_unit": "L",
                "emissions_tco2e": "0.26",
            },
            {
                "record_kind": "fuel_consumption",
                "fuel_or_material_type": "diesel",
                "normalised_quantity": "50",
                "normalised_unit": "kg",
                "emissions_tco2e": "0.16",
            },
        ],
    }
    c_fuels = {
        **current,
        "line_lineage": [
            {
                "record_kind": "fuel_consumption",
                "fuel_or_material_type": "diesel",
                "normalised_quantity": "80",
                "normalised_unit": "L",
                "emissions_tco2e": "0.21",
            },
            {
                "record_kind": "fuel_consumption",
                "fuel_or_material_type": "coal",
                "normalised_quantity": "40",
                "normalised_unit": "kg",
                "emissions_tco2e": "0.09",
            },
        ],
    }
    fuel_cmp = compare_two_periods(b_fuels, c_fuels, include_revenue=False)
    fuel_keys = {(f["fuel_type"], f["unit"]) for f in fuel_cmp["fuel_intensities"]}
    assert ("diesel", "L") in fuel_keys
    assert ("diesel", "kg") in fuel_keys
    assert ("coal", "kg") in fuel_keys
    assert len(fuel_keys) == 3

    # End-to-end API compare + private revenue_intensity + buyer 403
    app = phase1_env["app"]
    owner_c, me = _signup_user(
        app, email="at2@example.com", full_name="AT2 Owner", org_name="AT2 Works"
    )
    org_id = me["active_org"]["id"]
    fac_id = me["active_facility"]["id"]
    _create_and_approve_factor(
        owner_c, code="qa_grid_1", activity="electricity", scope=2, category="electricity", unit="kWh", value=1.0
    )

    p1 = _create_period(
        owner_c, fac_id, label="September 2026", start_date="2026-09-01", end_date="2026-09-30",
        production_quantity=10000.0, production_unit="kg", revenue_inr=1000000.0,
    )
    p2 = _create_period(
        owner_c, fac_id, label="October 2026", start_date="2026-10-01", end_date="2026-10-31",
        production_quantity=5000.0, production_unit="kg", revenue_inr=600000.0,
    )
    # Period revenue_inr: 0 vs None distinct, negative rejected 422
    neg_r = owner_c.post(
        "/api/orgs/periods",
        headers=_h(owner_c),
        json={
            "facility_id": fac_id, "label": "Invalid Rev", "start_date": "2026-12-01",
            "end_date": "2026-12-31", "revenue_inr": -10,
        },
    )
    assert neg_r.status_code == 422
    zero_p = _create_period(
        owner_c, fac_id, label="December 2026", start_date="2026-12-01", end_date="2026-12-31",
        production_quantity=None, production_unit=None, revenue_inr=0.0,
    )
    assert zero_p["revenue_inr"] == 0.0

    r1 = _create_record(
        owner_c, facility_id=fac_id, period_id=p1["id"], record_kind="electricity",
        activity_name="Grid Sep", fuel_or_material_type="electricity",
        quantity=100000.0, original_unit="kWh", document_number="SEP-1",
    )
    _approve_record(owner_c, r1)
    r2 = _create_record(
        owner_c, facility_id=fac_id, period_id=p2["id"], record_kind="electricity",
        activity_name="Grid Oct", fuel_or_material_type="electricity",
        quantity=70000.0, original_unit="kWh", document_number="OCT-1",
    )
    _approve_record(owner_c, r2)
    assert owner_c.get(f"/api/ledger/calculate?facility_id={fac_id}&period_id={p1['id']}&persist=true").status_code == 200
    assert owner_c.get(f"/api/ledger/calculate?facility_id={fac_id}&period_id={p2['id']}&persist=true").status_code == 200

    api_cmp = owner_c.get(
        f"/api/planning/compare?baseline_period_id={p1['id']}&current_period_id={p2['id']}&facility_id={fac_id}"
    )
    assert api_cmp.status_code == 200, api_cmp.text
    body = api_cmp.json()
    assert body["abs_change_t"] == -30.0
    assert body["adjusted_saving_t"] == -20.0
    assert body["flags"]["falling_total_worsening_efficiency"] is True
    assert body["decomposition"]["bridge_reconciles"] is True
    assert body["revenue_intensity"]["is_private"] is True
    assert body["revenue_intensity"]["baseline_intensity_kg_per_lakh"] == 10000.0

    # Buyer MUST receive 403 on private compare & forecasts
    buyer_c = _invite_member(app, owner_c, org_id=org_id, email="buyer_at2@example.com", role="buyer_reviewer")
    assert buyer_c.get(
        f"/api/planning/compare?baseline_period_id={p1['id']}&current_period_id={p2['id']}"
    ).status_code == 403
    assert buyer_c.get(f"/api/planning/forecasts?facility_id={fac_id}").status_code == 403


# ---------------------------------------------------------------------------
# AT#3: Financial math, null vs 0 capex, exact optimizer vs exhaustive enum
# ---------------------------------------------------------------------------


def _brute_force_best(
    options: Sequence[Dict[str, Any]],
    *,
    budget: Optional[Decimal],
    objective: str,
    target_tco2e: Optional[Decimal] = None,
    carbon_weight: Decimal = Decimal("0.5"),
    overlap_mode: str = "disallow_multiple",
) -> Tuple[Optional[Tuple[str, ...]], Optional[Tuple[Any, ...]]]:
    """Independent 2^n exhaustive enumeration cross-check mirroring constraints."""
    by_id = {o["id"]: o for o in options}
    # Normalization matching optimizer_service
    norm_net = sum((max(Decimal("0"), Decimal(str(o["_net"]))) for o in options), Decimal("0")) or Decimal("1")
    norm_co2 = sum((max(Decimal("0"), Decimal(str(o["_co2"]))) for o in options), Decimal("0")) or Decimal("1")

    def _compat_ok(sel: List[Dict[str, Any]]) -> bool:
        present: Set[str] = set()
        for o in sel:
            present.add(o["id"].lower())
            cg = (o.get("compatibility_group") or "").strip().lower()
            if cg and not cg.startswith(("conflict:", "requires:")):
                present.add(cg)
        seen_conf: Set[str] = set()
        seen_fam: Dict[str, str] = {}
        for o in sel:
            cg = (o.get("compatibility_group") or "").strip().lower()
            if cg.startswith("conflict:"):
                k = cg.split(":", 1)[1]
                if k in seen_conf:
                    return False
                seen_conf.add(k)
            elif cg.startswith("requires:"):
                req = cg.split(":", 1)[1]
                if req not in present:
                    return False
            elif ":" in cg:
                fk, fv = cg.split(":", 1)
                if fk in seen_fam and seen_fam[fk] != fv:
                    return False
                seen_fam[fk] = fv
        return True

    best_ids: Optional[Tuple[str, ...]] = None
    best_key: Optional[Tuple[Any, ...]] = None

    for r in range(len(options) + 1):
        for combo in itertools.combinations(options, r):
            sel_ids = {o["id"] for o in combo}
            # Mandatory check
            if any(o.get("is_mandatory") and o["id"] not in sel_ids for o in options):
                continue
            # Depends_on check
            if any(d not in sel_ids for o in combo for d in o.get("depends_on", [])):
                continue
            # Mutually exclusive group
            me_groups = [o["mutually_exclusive_group"] for o in combo if o.get("mutually_exclusive_group")]
            if len(me_groups) != len(set(me_groups)):
                continue
            # Overlap group
            if overlap_mode == "disallow_multiple":
                ov_groups = [o["overlap_group"] for o in combo if o.get("overlap_group")]
                if len(ov_groups) != len(set(ov_groups)):
                    continue
            # Compatibility group
            if not _compat_ok(list(combo)):
                continue

            spent = sum((o["_cost"] for o in combo), Decimal("0"))
            net = sum((o["_net"] for o in combo), Decimal("0"))
            co2 = sum((o["_co2"] for o in combo), Decimal("0"))
            npv = sum((o["_npv"] for o in combo), Decimal("0"))
            if budget is not None and spent > budget:
                continue
            if target_tco2e is not None and target_tco2e > 0 and co2 < target_tco2e:
                continue

            ids_t = tuple(sorted(sel_ids))
            if objective == "max_net_savings":
                key: Tuple[Any, ...] = (-net, spent, -co2, -npv, ids_t)
            elif objective == "max_avoided_emissions":
                key = (-co2, spent, -net, -npv, ids_t)
            elif objective == "min_investment_for_target":
                key = (spent, -co2, -net, -npv, ids_t)
            elif objective == "max_npv":
                key = (-npv, spent, -co2, -net, ids_t)
            elif objective == "shortest_payback":
                if not ids_t:
                    key = (2, Decimal("0"), spent, -net, -co2, ids_t)
                elif net <= 0:
                    key = (1, Decimal("0"), spent, -net, -co2, ids_t)
                else:
                    with localcontext() as ctx:
                        ctx.prec = 40
                        pb = (spent * Decimal("12")) / net
                    key = (0, pb, spent, -net, -co2, ids_t)
            else:  # balanced_cost_carbon
                with localcontext() as ctx:
                    ctx.prec = 40
                    score = (Decimal("1") - carbon_weight) * (net / norm_net) + carbon_weight * (co2 / norm_co2)
                key = (-score, spent, -net, -co2, ids_t)

            if best_key is None or key < best_key:
                best_key = key
                best_ids = ids_t

    return best_ids, best_key


def test_at3_financial_math_exact_optimizer_and_api(phase1_env):
    from app.services.optimizer_service import compute_npv, optimize_portfolio

    # 1. Exact AT#3 financial checks: ₹9,600 / 60 kWh/mo / ₹960 annual extra
    base_opt = {
        "id": "vfd-1",
        "name": "Small VFD",
        "upfront_cost_inr": "9600",
        "monthly_kwh_saved": "60",
        "annual_extra_cost_inr": "960",
        "lifetime_years": 5,
    }
    res_8 = optimize_portfolio(
        [base_opt],
        budget_inr="50000",
        default_tariff_inr="8",
        electricity_factor_kg_per_kwh="0.7",
        discount_rate="0.005",
        lifetime_years=5,
        objective="max_net_savings",
    )
    opt8 = res_8["all_options"][0]
    assert opt8["annual_gross_savings_inr"] == 5760.0
    assert opt8["annual_net_savings_inr"] == 4800.0
    assert opt8["simple_payback_months"] == 24.0
    assert opt8["simple_annual_return_pct"] == 50.0
    exp_npv_8 = compute_npv(Decimal("9600"), [Decimal("4800")] * 5, Decimal("0.005"))
    assert abs(Decimal(str(opt8["npv_inr"])) - exp_npv_8) < Decimal("0.02")

    res_10 = optimize_portfolio(
        [base_opt],
        budget_inr="50000",
        default_tariff_inr="10",
        electricity_factor_kg_per_kwh="0.7",
        discount_rate="0.01",
        lifetime_years=5,
        objective="max_net_savings",
    )
    opt10 = res_10["all_options"][0]
    assert opt10["annual_gross_savings_inr"] == 7200.0
    assert opt10["annual_net_savings_inr"] == 6240.0
    # 9600 * 12 / 6240 = 18.461538... mo
    assert abs(opt10["simple_payback_months"] - 18.5) <= 0.1
    assert abs(Decimal(opt10["exact"]["simple_payback_months"]) - Decimal("18.461538461538")) < Decimal("0.0001")
    exp_npv_10 = compute_npv(Decimal("9600"), [Decimal("6240")] * 5, Decimal("0.01"))
    assert abs(Decimal(str(opt10["npv_inr"])) - exp_npv_10) < Decimal("0.02")

    # 2. Null capex stays None (never coerced to 0), explicit 0 capex + recurring cost, negative returns
    r_null = optimize_portfolio(
        [{"id": "unk", "name": "Unknown Cost", "upfront_cost_inr": None, "monthly_kwh_saved": "50"}],
        budget_inr="50000",
        default_tariff_inr="8",
        electricity_factor_kg_per_kwh="0.7",
    )
    assert r_null["all_options"][0]["upfront_cost_inr"] is None
    assert r_null["all_options"][0]["eligible"] is False
    assert "missing_inputs" in r_null["all_options"][0]["ineligible_reason_codes"]
    assert r_null["solver_status"] == "missing_data"
    assert r_null["selected_option_ids"] == []

    r_zero = optimize_portfolio(
        [{"id": "z0", "name": "Zero Capex", "upfront_cost_inr": "0", "monthly_kwh_saved": "50", "annual_extra_cost_inr": "1200"}],
        planning_mode="zero_investment",
        default_tariff_inr="8",
        electricity_factor_kg_per_kwh="0.7",
    )
    assert r_zero["selected_option_ids"] == ["z0"]
    assert r_zero["chosen_actions"][0]["upfront_cost_inr"] == 0.0
    assert r_zero["chosen_actions"][0]["annual_net_savings_inr"] == 3600.0
    assert r_zero["verifier_passed"] is True

    r_neg = optimize_portfolio(
        [{"id": "neg", "name": "Negative ROI", "upfront_cost_inr": "1000", "monthly_kwh_saved": "10", "annual_extra_cost_inr": "5000"}],
        budget_inr="10000",
        default_tariff_inr="8",
        electricity_factor_kg_per_kwh="0.7",
    )
    assert r_neg["all_options"][0]["annual_net_savings_inr"] < 0
    assert r_neg["selected_option_ids"] == []

    # 3. Infeasible plan (impossible target / mandatory over budget)
    r_inf = optimize_portfolio(
        [{"id": "m1", "name": "Mandatory Costly", "upfront_cost_inr": "50000", "monthly_kwh_saved": "100", "is_mandatory": True}],
        budget_inr="1000",
        default_tariff_inr="8",
        electricity_factor_kg_per_kwh="0.7",
    )
    assert r_inf["solver_status"] == "infeasible"
    assert r_inf["is_globally_optimal"] is True
    assert r_inf["selected_option_ids"] == []

    # 4. Greedy loses to exact knapsack
    knap_opts = [
        {"id": "A", "name": "Greedy Trap", "upfront_cost_inr": "60", "annual_direct_savings_inr": "54", "lifetime_years": 5, "avoided_fuel_json": [{"annual_quantity": "10", "annual_savings_inr": "0", "factor_kg_per_unit": "100"}]},
        {"id": "B", "name": "Pair 1", "upfront_cost_inr": "50", "annual_direct_savings_inr": "40", "lifetime_years": 5, "avoided_fuel_json": [{"annual_quantity": "10", "annual_savings_inr": "0", "factor_kg_per_unit": "100"}]},
        {"id": "C", "name": "Pair 2", "upfront_cost_inr": "50", "annual_direct_savings_inr": "40", "lifetime_years": 5, "avoided_fuel_json": [{"annual_quantity": "10", "annual_savings_inr": "0", "factor_kg_per_unit": "100"}]},
    ]
    r_knap = optimize_portfolio(knap_opts, budget_inr="100", objective="max_net_savings")
    assert r_knap["solver_status"] == "optimal"
    assert r_knap["is_globally_optimal"] is True
    assert r_knap["verifier_passed"] is True
    assert r_knap["selected_option_ids"] == ["B", "C"]
    assert r_knap["portfolio"]["total_annual_net_savings_inr"] == 80.0

    # 5. Exhaustive enumeration cross-check across ALL 6 objectives & ALL constraints
    port_opts = [
        {
            "id": "p1", "name": "Prereq Meter", "upfront_cost_inr": "20", "annual_direct_savings_inr": "15",
            "lifetime_years": 5, "is_mandatory": True,
            "avoided_fuel_json": [{"annual_quantity": "5", "annual_savings_inr": "0", "factor_kg_per_unit": "1000"}],
        },
        {
            "id": "p2", "name": "Motor A", "upfront_cost_inr": "45", "annual_direct_savings_inr": "55",
            "lifetime_years": 5, "depends_on": ["p1"], "mutually_exclusive_group": "motor",
            "compatibility_group": "conflict:panel_x",
            "avoided_fuel_json": [{"annual_quantity": "2", "annual_savings_inr": "0", "factor_kg_per_unit": "1000"}],
        },
        {
            "id": "p3", "name": "Motor B", "upfront_cost_inr": "40", "annual_direct_savings_inr": "40",
            "lifetime_years": 5, "mutually_exclusive_group": "motor", "overlap_group": "ov_hvac",
            "compatibility_group": "family:v1",
            "avoided_fuel_json": [{"annual_quantity": "6", "annual_savings_inr": "0", "factor_kg_per_unit": "1000"}],
        },
        {
            "id": "p4", "name": "HVAC Seal", "upfront_cost_inr": "30", "annual_direct_savings_inr": "32",
            "lifetime_years": 5, "overlap_group": "ov_hvac", "compatibility_group": "requires:p1",
            "avoided_fuel_json": [{"annual_quantity": "3", "annual_savings_inr": "0", "factor_kg_per_unit": "1000"}],
        },
        {
            "id": "p5", "name": "Panel Upgrade", "upfront_cost_inr": "35", "annual_direct_savings_inr": "38",
            "lifetime_years": 5, "compatibility_group": "conflict:panel_x",
            "avoided_fuel_json": [{"annual_quantity": "4", "annual_savings_inr": "0", "factor_kg_per_unit": "1000"}],
        },
        {
            "id": "p6", "name": "Chiller Tune", "upfront_cost_inr": "25", "annual_direct_savings_inr": "26",
            "lifetime_years": 5, "compatibility_group": "family:v2",
            "avoided_fuel_json": [{"annual_quantity": "5", "annual_savings_inr": "0", "factor_kg_per_unit": "1000"}],
        },
    ]
    # Attach independent exact metrics for brute-force enumeration
    bf_opts = []
    for o in port_opts:
        cost = Decimal(o["upfront_cost_inr"])
        net = Decimal(o["annual_direct_savings_inr"])
        co2 = Decimal(o["avoided_fuel_json"][0]["annual_quantity"]) * Decimal(o["avoided_fuel_json"][0]["factor_kg_per_unit"]) / Decimal("1000")
        npv = compute_npv(cost, [net] * 5, Decimal("0.10"))
        bf_opts.append({**o, "_cost": cost, "_net": net, "_co2": co2, "_npv": npv})

    for obj in (
        "max_net_savings",
        "max_avoided_emissions",
        "min_investment_for_target",
        "max_npv",
        "shortest_payback",
        "balanced_cost_carbon",
    ):
        target = Decimal("10") if obj == "min_investment_for_target" else None
        mode = "target_constraint" if obj == "min_investment_for_target" else "fixed_budget"
        bf_ids, _ = _brute_force_best(bf_opts, budget=Decimal("100"), objective=obj, target_tco2e=target)
        assert bf_ids is not None, f"Test fixture infeasible for {obj}"
        got = optimize_portfolio(
            port_opts,
            budget_inr="100",
            planning_mode=mode,
            target_tco2e_reduction=str(target) if target is not None else None,
            discount_rate="0.10",
            lifetime_years=5,
            objective=obj,
            carbon_weight="0.5",
        )
        assert got["solver_status"] == "optimal", obj
        assert got["is_globally_optimal"] is True, obj
        assert got["verifier_passed"] is True, obj
        assert tuple(sorted(got["selected_option_ids"])) == bf_ids, f"{obj}: got={got['selected_option_ids']} expected={bf_ids}"

    # 6. ToD shift = 0 carbon; missing carbon keeps financial metrics
    r_tod = optimize_portfolio(
        [{"id": "tod", "name": "ToD Shift", "upfront_cost_inr": "0", "monthly_kwh_saved": "100", "is_tariff_shift_only": True}],
        budget_inr="10000", default_tariff_inr="8", electricity_factor_kg_per_kwh="0.7",
    )
    assert r_tod["all_options"][0]["annual_avoided_tco2e"] == 0.0

    r_no_cf = optimize_portfolio(
        [{"id": "ncf", "name": "No Elec Factor", "upfront_cost_inr": "9600", "monthly_kwh_saved": "60", "annual_extra_cost_inr": "960"}],
        budget_inr="50000", default_tariff_inr="8", electricity_factor_kg_per_kwh=None, discount_rate="0.005", lifetime_years=5,
    )
    ncf = r_no_cf["all_options"][0]
    assert ncf["annual_gross_savings_inr"] == 5760.0
    assert ncf["annual_net_savings_inr"] == 4800.0
    assert ncf["simple_payback_months"] == 24.0
    assert ncf["annual_avoided_tco2e"] is None
    assert ncf["carbon_status"] == "missing_factor"

    # 7. End-to-end API: null vs 0 capex, fuel-only without elec factor, checklists (9), Scenario save/restore
    app = phase1_env["app"]
    owner_c, me = _signup_user(
        app, email="at3@example.com", full_name="AT3 Owner", org_name="AT3 Factory"
    )
    fac_id = me["active_facility"]["id"]
    org_id = me["active_org"]["id"]

    # Null capex persists as None
    c_null = owner_c.post(
        "/api/planning/options",
        headers=_h(owner_c),
        json={"facility_id": fac_id, "name": "Unpriced Solar", "category": "custom", "upfront_cost_inr": None, "monthly_kwh_saved": 100},
    )
    assert c_null.status_code == 201, c_null.text
    assert c_null.json()["upfront_cost_inr"] is None

    # Fuel-only action optimizes WITHOUT electricity factor or electricity tariff!
    c_fuel = owner_c.post(
        "/api/planning/options",
        headers=_h(owner_c),
        json={
            "facility_id": fac_id,
            "name": "Boiler Tune-Up",
            "category": "custom",
            "upfront_cost_inr": 0,
            "annual_extra_cost_inr": 500,
            "is_zero_investment_candidate": True,
            "avoided_fuel_json": {"fuel_type": "diesel", "annual_quantity": 200, "unit_price_inr": 90, "factor_kg_per_unit": 2.66},
        },
    )
    assert c_fuel.status_code == 201, c_fuel.text
    fuel_opt_id = c_fuel.json()["id"]
    assert c_fuel.json()["upfront_cost_inr"] == 0.0

    # Array-form avoided_fuel_json & avoided_material_json match UI placeholder and optimizer
    c_fuel_arr = owner_c.post(
        "/api/planning/options",
        headers=_h(owner_c),
        json={
            "facility_id": fac_id,
            "name": "DG Idle Reduction",
            "category": "custom",
            "upfront_cost_inr": 0,
            "avoided_fuel_json": [
                {"fuel_type": "diesel", "annual_quantity": 100, "unit": "L", "unit_price_inr": 90, "factor_kg_per_unit": 2.66}
            ],
            "avoided_material_json": [
                {"material_type": "steel", "annual_quantity": 50, "unit": "kg", "unit_price_inr": 60, "factor_kg_per_unit": 1.60}
            ],
        },
    )
    assert c_fuel_arr.status_code == 201, c_fuel_arr.text
    assert isinstance(c_fuel_arr.json()["avoided_fuel_json"], list)
    assert isinstance(c_fuel_arr.json()["avoided_material_json"], list)
    arr_opt_r = owner_c.post(
        "/api/planning/optimize",
        headers=_h(owner_c),
        json={
            "facility_id": fac_id,
            "budget_inr": 0,
            "planning_mode": "zero_investment",
            "objective": "max_net_savings",
            "option_ids": [c_fuel_arr.json()["id"]],
        },
    )
    assert arr_opt_r.status_code == 200, arr_opt_r.text
    assert arr_opt_r.json()["selected_option_ids"] == [c_fuel_arr.json()["id"]]
    assert arr_opt_r.json()["verifier_passed"] is True
    assert arr_opt_r.json()["portfolio"]["total_annual_net_savings_inr"] == 12000.0

    opt_r = owner_c.post(
        "/api/planning/optimize",
        headers=_h(owner_c),
        json={
            "facility_id": fac_id,
            "budget_inr": 0,
            "planning_mode": "zero_investment",
            "objective": "max_net_savings",
            "option_ids": [fuel_opt_id],
        },
    )
    assert opt_r.status_code == 200, opt_r.text
    opt_data = opt_r.json()
    assert opt_data["selected_option_ids"] == [fuel_opt_id]
    assert opt_data["is_globally_optimal"] is True
    assert opt_data["verifier_passed"] is True

    # 9 checklists
    chk_r = owner_c.get("/api/planning/checklists")
    assert chk_r.status_code == 200, chk_r.text
    assert len(chk_r.json()["checklists"]) == 9

    # Full Scenario save & restore
    sc_r = owner_c.post(
        "/api/planning/scenarios",
        headers=_h(owner_c),
        json={
            "facility_id": fac_id,
            "name": "Zero-Capex Plan",
            "budget_inr": 0,
            "tariff_inr_per_kwh": 8.0,
            "objective": "max_net_savings",
            "target_tco2e_reduction": 0.5,
            "solver_status": "optimal",
            "is_globally_optimal": True,
            "constraints_json": {"overlap_mode": "disallow_multiple"},
            "evidence_versions_json": {"factors": ["v1"]},
            "selected_option_ids": [fuel_opt_id],
            "params": {"planning_mode": "zero_investment", "carbon_weight": 0.5},
            "result_summary": {"total_net_savings_inr": 17500},
        },
    )
    assert sc_r.status_code == 201, sc_r.text
    sc_id = sc_r.json()["id"]
    sc_get = owner_c.get(f"/api/planning/scenarios/{sc_id}")
    assert sc_get.status_code == 200, sc_get.text
    restored = sc_get.json()
    assert restored["planning_mode"] == "zero_investment"
    assert restored["target_tco2e_reduction"] == 0.5
    assert restored["solver_status"] == "optimal"
    assert restored["is_globally_optimal"] is True
    assert restored["selected_option_ids"] == [fuel_opt_id]
    assert restored["constraints_json"] == {"overlap_mode": "disallow_multiple"}
    assert restored["evidence_versions_json"] == {"factors": ["v1"]}

    # Buyer 403
    buyer_c = _invite_member(app, owner_c, org_id=org_id, email="buyer_at3@example.com", role="buyer_reviewer")
    assert buyer_c.get("/api/planning/options").status_code == 403
    assert buyer_c.get("/api/planning/checklists").status_code == 403


# ---------------------------------------------------------------------------
# AT#4: Local Voice Parser, privacy guarantees, RBAC, draft save
# ---------------------------------------------------------------------------


def test_at4_voice_parser_privacy_edge_cases_and_draft_save(phase1_env):
    from app.db.models import ActivityRecord

    app = phase1_env["app"]
    owner_c, me = _signup_user(
        app, email="at4@example.com", full_name="AT4 Owner", org_name="AT4 Mill"
    )
    org_id = me["active_org"]["id"]
    fac_id = me["active_facility"]["id"]
    period = _create_period(
        owner_c, fac_id, label="November 2026", start_date="2026-11-01", end_date="2026-11-30"
    )
    pid = period["id"]

    # Exact AT#4 sentence
    r = owner_c.post(
        "/api/ledger/voice/parse",
        headers=_h(owner_c),
        json={
            "transcript": "Aaj factory mein 50 litre diesel use hua aur 800 unit bijli consume hui",
            "reference_date": "2026-11-15",
            "facility_id": fac_id,
            "period_id": pid,
        },
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["draft_count"] == 2
    assert data["auto_approved"] is False
    assert data["auto_saved"] is False
    assert data["raw_audio_stored"] is False
    assert data["external_api_called"] is False
    assert data["requires_review"] is True

    by_mat = {d["fuel_or_material_type"]: d for d in data["drafts"]}
    assert by_mat["diesel"]["quantity"] == 50.0
    assert by_mat["diesel"]["original_unit"] == "L"
    assert by_mat["electricity"]["quantity"] == 800.0
    assert by_mat["electricity"]["original_unit"] == "kWh"

    # Voice parse MUST NOT write to DB
    with phase1_env["SessionLocal"]() as db:
        assert list(db.scalars(select(ActivityRecord).where(ActivityRecord.org_id == org_id)).all()) == []

    # Reject raw audio field with 422
    bad_audio = owner_c.post(
        "/api/ledger/voice/parse",
        headers=_h(owner_c),
        json={"transcript": "50 litre diesel", "audio": "UklGRiQAAABXQVZF"},
    )
    assert bad_audio.status_code == 422

    # Devanagari digits, lakh, crore
    r_dev = owner_c.post(
        "/api/ledger/voice/parse",
        headers=_h(owner_c),
        json={"transcript": "१,२०,००० kWh bijli aur 2 lakh L diesel aur 1 crore kg steel"},
    )
    assert r_dev.status_code == 200, r_dev.text
    dev_drafts = {d["fuel_or_material_type"]: d for d in r_dev.json()["drafts"]}
    assert dev_drafts["electricity"]["quantity"] == 120000.0
    assert dev_drafts["diesel"]["quantity"] == 200000.0
    assert dev_drafts["steel"]["quantity"] == 10000000.0

    # `kal` ambiguity
    r_kal = owner_c.post(
        "/api/ledger/voice/parse",
        headers=_h(owner_c),
        json={"transcript": "Kal 40 litre diesel use hua", "reference_date": "2026-11-15"},
    )
    assert r_kal.status_code == 200, r_kal.text
    kal_draft = r_kal.json()["drafts"][0]
    assert "ambiguous_date" in kal_draft["flags"]
    assert len(kal_draft["possible_dates"]) == 2

    # Rupee-only
    r_inr = owner_c.post(
        "/api/ledger/voice/parse",
        headers=_h(owner_c),
        json={"transcript": "Aaj 5000 rupees diesel khareeda"},
    )
    assert r_inr.status_code == 200, r_inr.text
    inr_d = r_inr.json()["drafts"][0]
    assert inr_d["quantity"] is None
    assert inr_d["amount_inr"] == 5000.0

    # Unsupported material/unit flagged
    r_unsup = owner_c.post(
        "/api/ledger/voice/parse",
        headers=_h(owner_c),
        json={"transcript": "5 cylinder lpg aur 100 kg plastic"},
    )
    assert r_unsup.status_code == 200, r_unsup.text
    flags_all = [f for d in r_unsup.json()["drafts"] for f in d.get("flags", [])]
    assert any("unsupported_unit" in f for f in flags_all)
    assert any("unsupported_material" in f for f in flags_all)

    # Save parsed draft strictly as draft with entry_method='voice_local'
    d0 = by_mat["diesel"]
    saved = _create_record(
        owner_c,
        facility_id=fac_id,
        period_id=pid,
        record_kind=d0["record_kind"],
        activity_name=d0["activity_name"],
        fuel_or_material_type=d0["fuel_or_material_type"],
        quantity=d0["quantity"],
        original_unit=d0["original_unit"],
        entry_method="voice_local",
        estimation_status="unknown",
        review_status="draft",
    )
    assert saved["review_status"] == "draft"
    assert saved["entry_method"] == "voice_local"

    # Buyer RBAC 403
    buyer_c = _invite_member(app, owner_c, org_id=org_id, email="buyer_at4@example.com", role="buyer_reviewer")
    assert buyer_c.post(
        "/api/ledger/voice/parse",
        headers=_h(buyer_c),
        json={"transcript": "50 litre diesel"},
    ).status_code == 403


# ---------------------------------------------------------------------------
# Task C: Data Quality, Self-Assessment Monotonicity, Anomalies, Review Audit
# ---------------------------------------------------------------------------


def test_task_c_data_quality_monotonicity_anomalies_and_rbac(phase1_env):
    from app.db.models import AuditEvent
    from app.services.data_quality_service import compute_data_evidence_summary, detect_anomalies

    # Pure service monotonicity & insufficient_information guard
    unconf = compute_data_evidence_summary(
        records=[{"id": "r1", "record_kind": "electricity", "quantity": "100", "original_unit": "kWh", "issue_date": "2026-11-01", "document_id": "d1", "review_status": "approved", "duplicate_status": "unique"}],
        documents_by_id={"d1": {"id": "d1", "storage_status": "stored"}},
        import_batches_by_id={},
        latest_snapshot={"breakdown_json": {"line_lineage": [{"record_id": "r1", "factor": {"verification_state": "verified_primary", "is_illustrative": False}}]}},
        period_expected_evidence=None,
        facility_expected_evidence=None,
        facility_id="f1",
        period_id="p1",
    )
    assert unconf["self_assessment"]["status"] == "insufficient_information"
    assert unconf["self_assessment"]["score"] is None

    empty_sum = compute_data_evidence_summary(
        records=[],
        documents_by_id={},
        import_batches_by_id={},
        latest_snapshot=None,
        period_expected_evidence=["electricity"],
        facility_expected_evidence=None,
        facility_id="f1",
        period_id="p1",
    )
    assert empty_sum["self_assessment"]["status"] == "insufficient_information"
    assert empty_sum["self_assessment"]["score"] is None

    rec_base = {
        "id": "r1", "record_kind": "electricity", "quantity": "100", "original_unit": "kWh",
        "issue_date": "2026-11-01", "document_id": "d1", "review_status": "approved",
        "duplicate_status": "unique", "entry_method": "document_extraction",
    }
    snap_base = {"breakdown_json": {"line_lineage": [{"record_id": "r1", "factor": {"verification_state": "verified_primary", "is_illustrative": False}}]}}
    s_complete = compute_data_evidence_summary(
        records=[rec_base],
        documents_by_id={"d1": {"id": "d1", "storage_status": "stored"}},
        import_batches_by_id={},
        latest_snapshot=snap_base,
        period_expected_evidence=["electricity"],
        facility_expected_evidence=None,
        facility_id="f1",
        period_id="p1",
    )
    s_missing = compute_data_evidence_summary(
        records=[rec_base],
        documents_by_id={"d1": {"id": "d1", "storage_status": "stored"}},
        import_batches_by_id={},
        latest_snapshot=snap_base,
        period_expected_evidence=["electricity", "fuel_consumption"],
        facility_expected_evidence=None,
        facility_id="f1",
        period_id="p1",
    )
    assert s_complete["self_assessment"]["score"] > s_missing["self_assessment"]["score"]

    # Anomaly detection coverage: MAD, IQR, zero-spread, repeated, gap, conflict, intensity
    def _mk_series(vals: List[float], *, prod: float = 100.0, skip_month: Optional[int] = None):
        periods, recs, snaps = [], [], {}
        for idx, v in enumerate(vals, start=1):
            if skip_month and idx == skip_month:
                continue
            pid = f"p{idx}"
            periods.append({
                "id": pid, "label": f"2026-{idx:02d}", "year": 2026, "month": idx,
                "start_date": f"2026-{idx:02d}-01", "end_date": f"2026-{idx:02d}-28",
                "production_quantity": str(prod), "production_unit": "kg",
            })
            recs.append({
                "id": f"r{idx}", "period_id": pid, "record_kind": "electricity",
                "fuel_or_material_type": "electricity", "quantity": str(v),
                "normalised_quantity": str(v), "normalised_unit": "kWh", "original_unit": "kWh",
                "review_status": "approved", "duplicate_status": "unique",
            })
            snaps[pid] = {"total_tco2e": str(v / 100.0)}
        return periods, recs, snaps

    # MAD outlier (spread > 0, huge spike)
    p_mad, r_mad, s_mad = _mk_series([100, 102, 98, 101, 99, 500])
    mad_res = detect_anomalies(facility_id="f1", periods=p_mad, records=r_mad, snapshots_by_period=s_mad)
    assert any("mad" in a["method"].lower() for a in mad_res["alerts"])

    # Zero-spread relative shift (MAD==0, IQR==0)
    p_zs, r_zs, s_zs = _mk_series([100, 100, 100, 100, 100, 300])
    zs_res = detect_anomalies(facility_id="f1", periods=p_zs, records=r_zs, snapshots_by_period=s_zs)
    assert any("zero_spread" in a["method"].lower() for a in zs_res["alerts"])
    # Repeated identical non-zero runs (>= 3 consecutive)
    assert any("repeat" in a["metric_type"].lower() or "repeat" in a["method"].lower() for a in zs_res["alerts"])

    # IQR fallback (MAD == 0, IQR > 0: e.g. [90, 100, 100, 100, 110, 200] -> median 100, MAD 0, Q1=100, Q3=105? Let's use 6 priors with IQR > 0 & MAD == 0: [10, 100, 100, 100, 100, 100, 200, 300])
    p_iqr, r_iqr, s_iqr = _mk_series([50, 50, 100, 100, 100, 100, 150, 150, 500])
    iqr_res = detect_anomalies(facility_id="f1", periods=p_iqr, records=r_iqr, snapshots_by_period=s_iqr)
    assert any("iqr" in a["method"].lower() for a in iqr_res["alerts"])

    # Monthly gap + conflict + intensity shift
    p_gap, r_gap, s_gap = _mk_series([100, 100, 100, 100, 100], skip_month=3)
    r_gap.append({
        "id": "rc", "period_id": "p5", "record_kind": "electricity",
        "fuel_or_material_type": "electricity", "quantity": "999",
        "original_unit": "kWh", "review_status": "conflict", "duplicate_status": "conflict",
    })
    s_gap["p5"] = {"total_tco2e": "5.0"}  # sharp intensity shift vs prior 1.0
    gc_res = detect_anomalies(facility_id="f1", periods=p_gap, records=r_gap, snapshots_by_period=s_gap)
    mtypes = {a["metric_type"] for a in gc_res["alerts"]}
    assert "missing_monthly_period" in mtypes
    assert "contradictory_quantity" in mtypes
    assert any("intensity" in m or "emission" in m for m in mtypes)

    # End-to-end API review reason enforcement, AuditEvent, Operator & Buyer RBAC
    app = phase1_env["app"]
    owner_c, me = _signup_user(
        app, email="taskc@example.com", full_name="TaskC Owner", org_name="TaskC Plant"
    )
    org_id = me["active_org"]["id"]
    fac_id = me["active_facility"]["id"]
    period = _create_period(
        owner_c, fac_id, label="November 2026", start_date="2026-11-01", end_date="2026-11-30"
    )
    pid = period["id"]

    # Conflict records to generate an alert
    _create_record(
        owner_c, facility_id=fac_id, period_id=pid, record_kind="electricity",
        activity_name="EB", fuel_or_material_type="electricity",
        quantity=100.0, original_unit="kWh", issuer="DISCOM", document_type="bill", document_number="B1",
    )
    _create_record(
        owner_c, facility_id=fac_id, period_id=pid, record_kind="electricity",
        activity_name="EB", fuel_or_material_type="electricity",
        quantity=200.0, original_unit="kWh", issuer="DISCOM", document_type="bill", document_number="B1",
    )

    alerts_r = owner_c.get(f"/api/evidence/alerts?facility_id={fac_id}&period_id={pid}")
    assert alerts_r.status_code == 200, alerts_r.text
    conflict_alert = next(a for a in alerts_r.json()["alerts"] if a["metric_type"] == "contradictory_quantity")
    akey = conflict_alert["alert_key"]

    # Blank reason for resolved / dismissed -> 422
    for st in ("resolved", "dismissed"):
        bad_rev = owner_c.post(
            f"/api/evidence/alerts/{akey}/review",
            headers=_h(owner_c),
            json={"facility_id": fac_id, "period_id": pid, "status": st, "reason": "   "},
        )
        assert bad_rev.status_code == 422

    # Valid reason -> 200 + AuditEvent written
    ok_rev = owner_c.post(
        f"/api/evidence/alerts/{akey}/review",
        headers=_h(owner_c),
        json={"facility_id": fac_id, "period_id": pid, "status": "resolved", "reason": "Verified meter re-read"},
    )
    assert ok_rev.status_code == 200, ok_rev.text
    assert ok_rev.json()["review_status"] == "resolved"
    with phase1_env["SessionLocal"]() as db:
        ev = db.scalar(
            select(AuditEvent).where(
                AuditEvent.org_id == org_id,
                AuditEvent.action == "evidence.anomaly_reviewed",
            )
        )
        assert ev is not None

    # Operator 403 on PUT /api/evidence/expectations
    op_c = _invite_member(
        app, owner_c, org_id=org_id, email="op_taskc@example.com", role="operator", facility_ids=[fac_id]
    )
    assert op_c.put(
        "/api/evidence/expectations",
        headers=_h(op_c),
        json={"facility_id": fac_id, "period_id": pid, "expected_evidence": ["electricity"]},
    ).status_code == 403
    assert owner_c.put(
        "/api/evidence/expectations",
        headers=_h(owner_c),
        json={"facility_id": fac_id, "period_id": pid, "expected_evidence": ["electricity"]},
    ).status_code == 200

    # Buyer 403 on all evidence routes
    buyer_c = _invite_member(app, owner_c, org_id=org_id, email="buyer_taskc@example.com", role="buyer_reviewer")
    assert buyer_c.get(f"/api/evidence/summary?facility_id={fac_id}&period_id={pid}").status_code == 403
    assert buyer_c.get(f"/api/evidence/alerts?facility_id={fac_id}&period_id={pid}").status_code == 403
    assert buyer_c.get(f"/api/evidence/drilldown?facility_id={fac_id}&period_id={pid}").status_code == 403
    assert buyer_c.put(
        "/api/evidence/expectations",
        headers=_h(buyer_c),
        json={"facility_id": fac_id, "expected_evidence": ["electricity"]},
    ).status_code == 403


# ---------------------------------------------------------------------------
# Task B: Published Emission Factors, Biogenic Memo, Adopt-Reference, Guidance
# ---------------------------------------------------------------------------


def test_task_b_factors_registry_adopt_and_guidance(phase1_env):
    from app.services.factor_registry import VERIFIED_PUBLISHED_REFERENCE_FACTORS

    assert len(VERIFIED_PUBLISHED_REFERENCE_FACTORS) == 25
    by_code = {f.code: f for f in VERIFIED_PUBLISHED_REFERENCE_FACTORS}

    assert by_code["desnz_2025_natural_gas_m3"].value == Decimal("2.06672")
    assert by_code["desnz_2025_lpg_kg"].value == Decimal("2.93936")
    assert by_code["desnz_2025_wood_pellets_kg"].biogenic_co2_memo_per_unit == Decimal("1.67718")

    app = phase1_env["app"]
    owner_c, _ = _signup_user(
        app, email="taskb@example.com", full_name="TaskB Owner", org_name="TaskB Co"
    )

    # Audit guidance: 15 items
    g_r = owner_c.get("/api/factors/audit-guidance")
    assert g_r.status_code == 200, g_r.text
    assert len(g_r.json()["guidance"]) == 15

    # Demo v1 cannot be adopted
    demo_adopt = owner_c.post(
        "/api/factors/adopt-reference",
        headers=_h(owner_c),
        json={"code": "demo_v1_electricity"},
    )
    assert demo_adopt.status_code == 400

    # Adopt published reference -> org draft, preserves biogenic_co2_memo_per_unit
    adopt_r = owner_c.post(
        "/api/factors/adopt-reference",
        headers=_h(owner_c),
        json={"code": "desnz_2025_wood_pellets_kg"},
    )
    assert adopt_r.status_code == 201, adopt_r.text
    adopted = adopt_r.json()
    assert adopted["review_status"] == "draft"
    assert adopted["requires_owner_approval"] is True
    assert adopted["biogenic_co2_memo_per_unit"] == 1.67718

    # Duplicate adopt -> 409
    dup_r = owner_c.post(
        "/api/factors/adopt-reference",
        headers=_h(owner_c),
        json={"code": "desnz_2025_wood_pellets_kg"},
    )
    assert dup_r.status_code == 409
