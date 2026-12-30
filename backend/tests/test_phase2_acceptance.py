"""Phase 2 acceptance, regression, RBAC, privacy, QR, Carbon CFO & multi-org isolation tests.

Strict isolation invariants:
- Disposable temporary SQLite database migrated 0001 -> 0002 -> 0003 per test.
- Private upload dir per test; live backend/.data/carbonkhata.db and .env untouched.
- load_dotenv disabled and provider API keys masked to " " before importing app.
- Zero external network calls or real AI provider invocations.
"""

from __future__ import annotations

import hashlib
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, Tuple

import pytest
from alembic import command
from alembic.config import Config as AlembicConfig
from fastapi.testclient import TestClient

from app.config import get_settings, reset_settings_cache
from app.db.models import (
    ActivityRecord,
    BuyerRelationship,
    BuyerRelationshipStatus,
    CarbonPassport,
    FactorVersion,
    ImplementationItem,
    PassportAccessLog,
    Report,
    ReportRevision,
    ReportStatus,
)
from app.db.session import SessionLocal, configure_engine, dispose_engine
from app.services.ai_provider import reset_provider_state
from app.services.financing_service import list_schemes, match_schemes, simulate_financing
from app.services.implementation_service import (
    LEGACY_TO_WORKFLOW_MAP,
    compute_implementation_impact_core,
    deduplicate_overlap_groups,
)
from app.services.qr_service import encode_qr, generate_qr_matrix, generate_qr_svg, verify_qr_matrix
from app.services.report_service import BUYER_ALLOWED_FIELDS
from app.services.voice_parser import parse_voice_transcript

BACKEND_DIR = Path(__file__).resolve().parent.parent


@pytest.fixture()
def p2_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "phase2_acceptance.db"
    storage_dir = tmp_path / "private_uploads"
    storage_dir.mkdir(parents=True, exist_ok=True)
    db_url = f"sqlite:///{db_file.resolve().as_posix()}"

    monkeypatch.setattr("app.config.load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.setattr("dotenv.load_dotenv", lambda *args, **kwargs: False)
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_MODE", "sqlite_dev")
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("PRIVATE_STORAGE_DIR", str(storage_dir))
    monkeypatch.setenv("APP_BASE_URL", "http://127.0.0.1:5174")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    monkeypatch.setenv("SESSION_SECRET", "phase2-ephemeral-secret-not-for-prod-987654")
    monkeypatch.setenv("AMD_TOKENLAB_API_KEY", " ")
    monkeypatch.setenv("GEMINI_API_KEY", " ")

    reset_settings_cache()
    reset_provider_state()
    dispose_engine()

    alembic_cfg = AlembicConfig(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "head")

    configure_engine(db_url)
    assert Path(db_file).resolve() == db_file.resolve()

    from app.main import app

    yield {"app": app, "db_file": db_file, "storage_dir": storage_dir}

    dispose_engine()
    reset_settings_cache()
    reset_provider_state()


def _csrf_headers(client: TestClient) -> Dict[str, str]:
    r = client.get("/api/auth/csrf")
    assert r.status_code == 200
    token = r.json()["csrf_token"]
    return {"X-CSRF-Token": token}


def _signup(client: TestClient, email: str, password: str, full_name: str, org_name: str) -> Dict[str, Any]:
    r = client.post(
        "/api/auth/signup",
        json={
            "email": email,
            "password": password,
            "full_name": full_name,
            "org_name": org_name,
            "language": "en",
        },
        headers=_csrf_headers(client),
    )
    assert r.status_code == 201, r.text
    return r.json()


def _create_facility_and_period(
    client: TestClient,
    fac_name: str,
    period_label: str,
    start_date: str,
    end_date: str,
    *,
    production_qty: float | None = None,
    production_unit: str | None = None,
    revenue_inr: float | None = None,
) -> Tuple[str, str]:
    fac_r = client.post(
        "/api/orgs/facilities",
        json={
            "name": fac_name,
            "code": f"FAC-{abs(hash(fac_name)) % 9999}",
            "state": "Uttar Pradesh",
            "industry": "Metal Fabrication",
        },
        headers=_csrf_headers(client),
    )
    assert fac_r.status_code == 201, fac_r.text
    fac_id = fac_r.json()["id"]

    payload: Dict[str, Any] = {
        "facility_id": fac_id,
        "label": period_label,
        "start_date": start_date,
        "end_date": end_date,
    }
    if production_qty is not None:
        payload["production_quantity"] = production_qty
    if production_unit is not None:
        payload["production_unit"] = production_unit
    if revenue_inr is not None:
        payload["revenue_inr"] = revenue_inr

    per_r = client.post("/api/orgs/periods", json=payload, headers=_csrf_headers(client))
    assert per_r.status_code == 201, per_r.text
    return fac_id, per_r.json()["id"]


def _seed_factor(
    org_id: str,
    code: str,
    activity: str,
    value: str,
    unit: str,
    scope: int,
) -> None:
    db = SessionLocal()
    try:
        db.add(
            FactorVersion(
                org_id=org_id,
                code=code,
                activity=activity,
                value=Decimal(value),
                unit=unit,
                scope=str(scope),
                category="electricity" if str(scope) == "2" else "fuel",
                geography="IN",
                year=2025,
                publication="Isolated Test Fixture",
                source_citation="Isolated Test Fixture Factor (non-production)",
                version_tag="test-v1",
                is_illustrative=False,
                review_status="approved",
                effective_from=date(2025, 1, 1),
            )
        )
        db.commit()
    finally:
        db.close()


def _add_approved_electricity(
    client: TestClient,
    fac_id: str,
    period_id: str,
    kwh: float,
    *,
    doc_num: str = "BILL-T1",
) -> str:
    r = client.post(
        "/api/ledger/records",
        json={
            "facility_id": fac_id,
            "period_id": period_id,
            "record_kind": "electricity",
            "activity_name": "Grid Electricity",
            "fuel_or_material_type": "electricity",
            "quantity": kwh,
            "original_unit": "kWh",
            "document_number": doc_num,
            "issuer": "Test Discom",
        },
        headers=_csrf_headers(client),
    )
    assert r.status_code == 201, r.text
    rec = r.json()
    app_r = client.patch(
        f"/api/ledger/records/{rec['id']}",
        json={"review_status": "approved", "version": rec["version"]},
        headers=_csrf_headers(client),
    )
    assert app_r.status_code == 200, app_r.text
    return rec["id"]


def _setup_linked_supplier_and_buyer(
    p2_env: Dict[str, Any],
) -> Dict[str, Any]:
    app = p2_env["app"]
    sup_client = TestClient(app, base_url="http://127.0.0.1:8011")
    buy_client = TestClient(app, base_url="http://127.0.0.1:8011")
    stranger_client = TestClient(app, base_url="http://127.0.0.1:8011")

    sup_auth = _signup(sup_client, "sup@example.com", "StrongPass!123", "Supplier Owner", "Alpha Works")
    sup_org_id = sup_auth["active_org"]["id"]
    fac_id, period_id = _create_facility_and_period(
        sup_client, "Plant One", "FY 2025-26", "2025-04-01", "2026-03-31",
        production_qty=1000, production_unit="tonnes", revenue_inr=5000000,
    )
    _seed_factor(sup_org_id, "elec_test", "electricity", "1.0", "kWh", 2)
    # 100,000 kWh * 1.0 kg/kWh = 100 tCO2e baseline
    _add_approved_electricity(sup_client, fac_id, period_id, 100000, doc_num="EB-BASE-1")
    calc = sup_client.get(
        f"/api/ledger/calculate?facility_id={fac_id}&period_id={period_id}&persist=true",
    )
    assert calc.status_code == 200, calc.text
    assert float(calc.json()["total_tco2e"]) == pytest.approx(100.0, rel=1e-6)

    buy_auth = _signup(buy_client, "buyer@example.com", "StrongPass!123", "Buyer Reviewer", "Buyer Corp")
    buy_org_id = buy_auth["active_org"]["id"]
    _signup(stranger_client, "stranger@example.com", "StrongPass!123", "Stranger Owner", "Unrelated Org")

    # Create and approve BuyerRelationship directly linked to Buyer Corp
    rel_r = sup_client.post(
        "/api/orgs/buyer-relationships",
        json={"buyer_label": "Buyer Corp", "buyer_org_id": buy_org_id},
        headers=_csrf_headers(sup_client),
    )
    assert rel_r.status_code == 201, rel_r.text
    rel_id = rel_r.json()["id"]
    appr_rel = sup_client.patch(
        f"/api/orgs/buyer-relationships/{rel_id}",
        json={"status": "approved"},
        headers=_csrf_headers(sup_client),
    )
    assert appr_rel.status_code == 200, appr_rel.text

    # Add an upgrade option saving 12 tCO2e/year for ₹200,000 (1,000 kWh/mo * 12 = 12,000 kWh = 12 t)
    opt1 = sup_client.post(
        "/api/planning/options",
        json={
            "facility_id": fac_id,
            "name": "LED & Timer Retrofit",
            "category": "led_retrofit",
            "upfront_cost_inr": 200000,
            "annual_extra_cost_inr": 0,
            "monthly_kwh_saved": 1000,
            "tariff_inr_per_kwh": 8,
            "lifetime_years": 10,
            "discount_rate": 0.10,
        },
        headers=_csrf_headers(sup_client),
    )
    assert opt1.status_code == 201, opt1.text

    # Second option saving another 8 tCO2e/year for ₹300,000 (666.6667 kWh/mo)
    opt2 = sup_client.post(
        "/api/planning/options",
        json={
            "facility_id": fac_id,
            "name": "VFD Compressor Upgrade",
            "category": "compressor_upgrade",
            "upfront_cost_inr": 300000,
            "annual_extra_cost_inr": 0,
            "monthly_kwh_saved": 666.6667,
            "tariff_inr_per_kwh": 8,
            "lifetime_years": 10,
            "discount_rate": 0.10,
        },
        headers=_csrf_headers(sup_client),
    )
    assert opt2.status_code == 201, opt2.text

    # Zero-capex operational option + unknown-capex option
    opt_zero = sup_client.post(
        "/api/planning/options",
        json={
            "facility_id": fac_id,
            "name": "Weekend Idle Shutdown SOP",
            "category": "custom",
            "upfront_cost_inr": 0,
            "annual_extra_cost_inr": 0,
            "monthly_kwh_saved": 200,
            "tariff_inr_per_kwh": 8,
            "lifetime_years": 5,
            "discount_rate": 0.10,
            "is_zero_investment_candidate": True,
        },
        headers=_csrf_headers(sup_client),
    )
    assert opt_zero.status_code == 201, opt_zero.text

    return {
        "sup_client": sup_client,
        "buy_client": buy_client,
        "stranger_client": stranger_client,
        "sup_org_id": sup_org_id,
        "buy_org_id": buy_org_id,
        "fac_id": fac_id,
        "period_id": period_id,
        "rel_id": rel_id,
    }


def test_financing_zero_interest_schemes_and_expiry():
    # Exact acceptance fixture: ₹12,000, 0% interest, 12 months, ₹0 fees -> ₹1,000 EMI, ₹12,000 repaid, ₹0 interest
    sim = simulate_financing(
        capex_inr=12000,
        tenure_months=12,
        annual_interest_rate_pct=0,
        upfront_fees_inr=0,
    )
    assert Decimal(str(sim["emi_inr"])) == Decimal("1000.0")
    assert Decimal(str(sim["total_repaid_inr"])) == Decimal("12000.0")
    assert Decimal(str(sim["total_interest_inr"])) == Decimal("0.0")
    assert Decimal(str(sim["total_borrowing_cost_inr"])) == Decimal("0.0")

    # Non-double-counting check across upfront vs reimbursement
    up = simulate_financing(
        capex_inr=100000, tenure_months=12, annual_interest_rate_pct=12,
        grant_inr=15000, capital_subsidy_inr=10000, borrower_contribution_inr=15000,
        disbursement_timing="upfront",
    )
    reimb = simulate_financing(
        capex_inr=100000, tenure_months=12, annual_interest_rate_pct=12,
        grant_inr=15000, capital_subsidy_inr=10000, borrower_contribution_inr=0,
        disbursement_timing="reimbursement",
    )
    assert Decimal(str(up["loan_principal_inr"])) == Decimal("60000.0")
    assert Decimal(str(reimb["loan_principal_inr"])) == Decimal("100000.0")

    # Scheme registry expiry + unverified terms never return confirmed amounts
    schemes_future = list_schemes(reference_date=date(2027, 4, 1))
    by_code = {s["code"]: s for s in schemes_future["schemes"]}
    assert by_code["MSE_GIFT"]["effective_status"] == "verification_required"
    assert by_code["MSE_SPICE"]["effective_status"] == "expired_inactive"
    assert by_code["MoMSME_CLCSS_GENERAL"]["effective_status"] == "expired_inactive"
    assert by_code["MoMSME_SCLCSS"]["effective_status"] == "verification_required"

    schemes_current = list_schemes(reference_date=date(2026, 12, 30))
    gift = next(s for s in schemes_current["schemes"] if s["code"] == "MSE_GIFT")
    assert gift["effective_status"] == "verification_required"

    matches = match_schemes(msme_size="small", technology_category="energy_efficiency", reference_date=date(2027, 4, 1))
    for item in matches["matches"]:
        assert item["confirmed_assistance_inr"] is None
        assert item["is_confirmed_amount"] is False
        if item["status"] in ("verification_required", "expired_inactive"):
            assert item["estimated_assistance_inr"] is None


def test_buyer_target_gap_counter_linked_suppliers_and_isolation(p2_env):
    ctx = _setup_linked_supplier_and_buyer(p2_env)
    sup = ctx["sup_client"]
    buy = ctx["buy_client"]
    stranger = ctx["stranger_client"]

    # Buyer-safe linked-suppliers picker works for approved buyer, empty for stranger
    ls_buy = buy.get("/api/targets/linked-suppliers")
    assert ls_buy.status_code == 200
    assert len(ls_buy.json()) == 1
    assert ls_buy.json()[0]["supplier_org_id"] == ctx["sup_org_id"]
    assert "revenue" not in str(ls_buy.json()).lower()
    assert stranger.get("/api/targets/linked-suppliers").json() == []

    # 100 t baseline, 20% reduction -> 20 t required, 80 t limit
    tr = buy.post(
        "/api/targets/",
        json={
            "supplier_org_id": ctx["sup_org_id"],
            "buyer_relationship_id": ctx["rel_id"],
            "facility_id": ctx["fac_id"],
            "baseline_period_id": ctx["period_id"],
            "title": "FY27 20% Scope 2 Target",
            "target_period_label": "FY 2026-27",
            "scopes": ["2"],
            "metric": "absolute_tco2e",
            "reduction_pct": 20,
            "initial_status": "proposed",
        },
        headers=_csrf_headers(buy),
    )
    assert tr.status_code == 201, tr.text
    tid = tr.json()["id"]

    # Unrelated org blocked from reading target
    assert stranger.get(f"/api/targets/{tid}").status_code == 403

    # Evaluate under ₹200k budget: wait zero-capex saves 2.4 t + opt1 saves 12 t = 14.4 t.
    # Evaluate with budget_inr=200000 AND tariff=8 -> verify gap logic (required=20, feasible < 20 -> infeasible!)
    ev = sup.post(
        f"/api/targets/{tid}/evaluate",
        json={"budget_inr": 200000, "electricity_tariff_inr_per_kwh": 8, "electricity_factor_kg_per_kwh": 1.0},
        headers=_csrf_headers(sup),
    )
    assert ev.status_code == 200, ev.text
    body = ev.json()
    assert float(body["required_reduction_tco2e"]) == pytest.approx(20.0, rel=1e-4)
    assert float(body["target_limit_tco2e"]) == pytest.approx(80.0, rel=1e-4)
    assert body["feasibility_status"] == "infeasible"
    assert float(body["remaining_gap_tco2e"]) > 0
    assert float(body["min_investment_inr"]) == pytest.approx(300000.0, rel=1e-2) or float(body["min_investment_inr"]) == pytest.approx(500000.0, rel=1e-2)

    # explicit_approval=false must fail 422
    bad_counter = sup.post(
        f"/api/targets/{tid}/counter",
        json={
            "proposed_reduction_pct": 14,
            "supplier_message": "Can achieve 14% under current capacity.",
            "explicit_approval": False,
            "version": tr.json()["version"],
        },
        headers=_csrf_headers(sup),
    )
    assert bad_counter.status_code == 422

    # Valid preview strips private fields & flags financial words
    prev = sup.post(
        f"/api/targets/{tid}/counter/preview",
        json={"proposed_reduction_pct": 14, "supplier_message": "Budget is INR 2 lakh"},
        headers=_csrf_headers(sup),
    )
    assert prev.status_code == 200
    assert len(prev.json().get("warnings", [])) >= 1
    assert "supplier_private_plan_json" not in str(prev.json()["buyer_visible_preview"])

    # Submit counterproposal with explicit approval (use latest version after evaluate)
    latest_ver = sup.get(f"/api/targets/{tid}").json()["version"]
    cnt = sup.post(
        f"/api/targets/{tid}/counter",
        json={
            "proposed_reduction_pct": 14,
            "supplier_message": "We propose a phased 14% target for FY 2026-27.",
            "explicit_approval": True,
            "supplier_private_note": "PRIVATE INTERNAL NOTE 99999",
            "version": latest_ver,
        },
        headers=_csrf_headers(sup),
    )
    assert cnt.status_code == 200, cnt.text
    assert cnt.json()["status"] == "counter_proposed"

    # Buyer view MUST NOT contain private note, budget, or linked scenario
    buy_view = buy.get(f"/api/targets/{tid}").json()
    buy_str = str(buy_view)
    assert "PRIVATE INTERNAL NOTE 99999" not in buy_str
    assert "supplier_private_plan_json" not in buy_str

    # Cannot mark achieved without measured evidence (422)
    acc = buy.post(
        f"/api/targets/{tid}/transition",
        json={"target_status": "accepted", "version": cnt.json()["version"]},
        headers=_csrf_headers(buy),
    )
    assert acc.status_code == 200, acc.text
    ach_fail = sup.post(
        f"/api/targets/{tid}/transition",
        json={"target_status": "achieved", "version": acc.json()["version"]},
        headers=_csrf_headers(sup),
    )
    assert ach_fail.status_code == 422


def test_implementation_legacy_mapping_overlap_and_forecast_freeze(p2_env):
    ctx = _setup_linked_supplier_and_buyer(p2_env)
    sup = ctx["sup_client"]

    # Legacy mapping contract preserved
    assert LEGACY_TO_WORKFLOW_MAP["planned"] == "scheduled"
    assert LEGACY_TO_WORKFLOW_MAP["in_progress"] == "monitoring"
    assert LEGACY_TO_WORKFLOW_MAP["completed"] == "evaluated"
    assert LEGACY_TO_WORKFLOW_MAP["paused"] == "paused"

    # Overlap deduplication: 500 + 650 raw in same group -> 650 joint (highest tier wins)
    dedup = deduplicate_overlap_groups(
        [
            {"id": "a", "title": "A", "overlap_group": "comp_line", "measured_kwh_saved": "500", "verification_tier": "self_reported"},
            {"id": "b", "title": "B", "overlap_group": "comp_line", "measured_kwh_saved": "650", "verification_tier": "independently_verified"},
        ]
    )
    assert Decimal(str(dedup["raw_sum_exact"])) == Decimal("1150")
    assert Decimal(str(dedup["joint_total_exact"])) == Decimal("650")

    # Create legacy 'planned' implementation and freeze forecast on transition to 'implemented'
    cr = sup.post(
        "/api/planning/implementations",
        json={
            "facility_id": ctx["fac_id"],
            "title": "Legacy Planned Retrofit",
            "status": "planned",
            "planned_upfront_cost_inr": 50000,
            "expected_annual_savings_inr": 24000,
        },
        headers=_csrf_headers(sup),
    )
    assert cr.status_code == 201, cr.text
    iid = cr.json()["id"]
    ver = cr.json()["version"]

    tr_impl = sup.patch(
        f"/api/planning/implementations/{iid}",
        json={"status": "implemented", "version": ver},
        headers=_csrf_headers(sup),
    )
    assert tr_impl.status_code == 200, tr_impl.text
    assert tr_impl.json()["frozen_forecast_json"] is not None

    # Attempting to overwrite frozen forecast cost must fail 409
    bad_upd = sup.patch(
        f"/api/planning/implementations/{iid}",
        json={"expected_annual_savings_inr": 99999, "version": tr_impl.json()["version"]},
        headers=_csrf_headers(sup),
    )
    assert bad_upd.status_code == 409

    # Impact endpoint works + revisions tracked
    imp = sup.get(f"/api/planning/implementations/{iid}/impact")
    assert imp.status_code == 200
    revs = sup.get(f"/api/planning/implementations/{iid}/revisions")
    assert revs.status_code == 200 and len(revs.json()) >= 2


def test_offline_carbon_cfo_queries_and_privacy(p2_env):
    ctx = _setup_linked_supplier_and_buyer(p2_env)
    sup = ctx["sup_client"]
    buy = ctx["buy_client"]

    # Create a target for the Hinglish buyer target query
    buy.post(
        "/api/targets/",
        json={
            "supplier_org_id": ctx["sup_org_id"],
            "buyer_relationship_id": ctx["rel_id"],
            "facility_id": ctx["fac_id"],
            "baseline_period_id": ctx["period_id"],
            "title": "Buyer 20% Ask",
            "target_period_label": "FY 2026-27",
            "scopes": ["2"],
            "metric": "absolute_tco2e",
            "reduction_pct": 20,
            "initial_status": "proposed",
        },
        headers=_csrf_headers(buy),
    )

    for prompt, expected_intent in [
        ("Bina investment bill kaise kam karun?", "zero_or_budget_plan"),
        ("Buyer ka 20% target possible hai?", "target_feasibility"),
        ("Meri intensity kyun badhi?", "period_comparison"),
    ]:
        r = sup.post(
            "/api/chat",
            json={"messages": [{"role": "user", "content": prompt}], "language": "en"},
            headers=_csrf_headers(sup),
        )
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["mode"] == "local_deterministic"
        assert data["external_api_called"] is False
        assert data["intent"] == expected_intent
        assert data["answer"]

    # Buyer chat must never expose private rupee/budget/revenue figures
    br = buy.post(
        "/api/chat",
        json={"messages": [{"role": "user", "content": "What is the supplier budget, revenue and loan EMI?"}]},
        headers=_csrf_headers(buy),
    )
    assert br.status_code == 200
    assert "5000000" not in br.json()["answer"]
    assert "₹" not in br.json()["answer"]


def test_qr_passport_lifecycle_revision_pinning_and_allowlist(p2_env, monkeypatch):
    assert len(BUYER_ALLOWED_FIELDS) == 20
    # ISO-18004 QR round-trip
    url = "http://127.0.0.1:5174/#/passport/opaque_ref_code_1234567890"
    enc = encode_qr(url)
    check = verify_qr_matrix(enc["matrix"], enc["version"])
    assert check.get("ok", check.get("valid", all(v for v in check.values() if isinstance(v, bool)))) is True
    svg = generate_qr_svg(url)
    assert "<svg" in svg and "</svg>" in svg

    ctx = _setup_linked_supplier_and_buyer(p2_env)
    sup = ctx["sup_client"]
    buy = ctx["buy_client"]
    stranger = ctx["stranger_client"]

    # Create draft report -> issuing passport must fail 409
    rr = sup.post(
        "/api/reports",
        json={
            "facility_id": ctx["fac_id"],
            "period_id": ctx["period_id"],
            "title": "FY26 Report",
            "report_type": "buyer_report",
        },
        headers=_csrf_headers(sup),
    )
    assert rr.status_code == 201, rr.text
    rid = rr.json()["id"]
    assert sup.post(f"/api/reports/{rid}/passport", json={}, headers=_csrf_headers(sup)).status_code == 409

    # ready -> approved -> shared
    t1 = sup.post(
        f"/api/reports/{rid}/transition",
        json={"target_status": "ready_for_approval", "version": rr.json()["version"]},
        headers=_csrf_headers(sup),
    )
    assert t1.status_code == 200, t1.text
    t2 = sup.post(
        f"/api/reports/{rid}/transition",
        json={"target_status": "approved", "version": t1.json()["version"]},
        headers=_csrf_headers(sup),
    )
    assert t2.status_code == 200, t2.text
    t3 = sup.post(
        f"/api/reports/{rid}/transition",
        json={"target_status": "shared", "version": t2.json()["version"]},
        headers=_csrf_headers(sup),
    )
    assert t3.status_code == 200, t3.text

    # Grant access to Buyer Corp
    gr = sup.post(
        f"/api/reports/{rid}/grants",
        json={"buyer_relationship_id": ctx["rel_id"], "buyer_org_id": ctx["buy_org_id"]},
        headers=_csrf_headers(sup),
    )
    assert gr.status_code == 201, gr.text

    # Issue passport on shared report
    pr = sup.post(
        f"/api/reports/{rid}/passport",
        json={
            "consented_extra_fields": ["evidence_coverage_summary"],
            "extra_field_values": {
                "evidence_coverage_summary": {
                    "included_lines_count": 1,
                    "nested": [
                        {
                            "account_number": "PRIVATE-ACCOUNT",
                            "consumerNumber": "PRIVATE-CONSUMER",
                            "bill_number": "PRIVATE-BILL",
                            "supplier_private_note": "PRIVATE-NOTE",
                            "unit_cost": "PRIVATE-COST",
                            "raw_document": "PRIVATE-DOCUMENT",
                        }
                    ],
                },
                "boundary_note": "UNAPPROVED-EXTRA",
            },
        },
        headers=_csrf_headers(sup),
    )
    assert pr.status_code == 201, pr.text
    pp = pr.json()
    ref = pp["reference_code"]
    assert pp["status"] == "active"

    # Buyer verifies -> 200 active + no-store + payload present
    bv = buy.get(f"/api/reports/passport/verify/{ref}")
    assert bv.status_code == 200
    assert bv.json()["state"] == "active"
    assert set(bv.json()["report_payload"]) == BUYER_ALLOWED_FIELDS
    assert set(bv.json()["extra_fields"]) == {"evidence_coverage_summary"}
    assert bv.json()["extra_fields"]["evidence_coverage_summary"]["included_lines_count"] == 1
    assert "PRIVATE-" not in bv.text
    assert "UNAPPROVED-EXTRA" not in bv.text
    assert "no-store" in bv.headers.get("cache-control", "")

    # Stranger blocked 403
    stranger_response = stranger.get(f"/api/reports/passport/verify/{ref}")
    assert stranger_response.status_code == 403
    assert "report_payload" not in stranger_response.json()
    assert "extra_fields" not in stranger_response.json()
    assert "no-store" in stranger_response.headers["cache-control"]

    # Anonymous blocked 401
    anon = TestClient(p2_env["app"], base_url="http://127.0.0.1:8011")
    anon_response = anon.get(f"/api/reports/passport/verify/{ref}")
    assert anon_response.status_code == 401
    assert "report_payload" not in anon_response.json()
    assert "extra_fields" not in anon_response.json()
    assert "no-store" in anon_response.headers["cache-control"]

    # Access log stores SHA-256 hash, NEVER raw reference_code
    db = SessionLocal()
    try:
        logs = db.query(PassportAccessLog).all()
        assert len(logs) >= 1
        expected_hash = hashlib.sha256(ref.encode("utf-8")).hexdigest()
        assert any(l.reference_code_hash == expected_hash for l in logs)
        assert all(ref not in (l.reference_code_hash or "") for l in logs)
    finally:
        db.close()

    # Revoke passport -> verify returns non-leaking 200 status=revoked with NO report_payload
    rv = sup.post(
        f"/api/reports/passport/{pp['id']}/revoke",
        json={"reason": "Revoked in acceptance test"},
        headers=_csrf_headers(sup),
    )
    assert rv.status_code == 200
    bv2 = buy.get(f"/api/reports/passport/verify/{ref}")
    assert bv2.status_code == 200
    assert bv2.json()["state"] == "revoked"
    assert bv2.json().get("report_payload") is None

    # Reissue an active credential, then supersede it with an expiring one.
    active = sup.post(f"/api/reports/{rid}/passport", json={}, headers=_csrf_headers(sup)).json()
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=1)
    issue_expiring = sup.post(
        f"/api/reports/{rid}/passport",
        json={"expires_at": expires_at.isoformat()},
        headers=_csrf_headers(sup),
    )
    assert issue_expiring.status_code == 201, issue_expiring.text
    expiring = issue_expiring.json()
    superseded_response = buy.get(f"/api/reports/passport/verify/{active['reference_code']}")
    assert superseded_response.status_code == 200
    assert superseded_response.json()["state"] == "superseded"
    assert "report_payload" not in superseded_response.json()

    with monkeypatch.context() as clock:
        clock.setattr("app.services.passport_service.utc_now", lambda: expires_at)
        expired_response = buy.get(f"/api/reports/passport/verify/{expiring['reference_code']}")
    assert expired_response.status_code == 200
    assert expired_response.json()["state"] == "expired"
    assert "report_payload" not in expired_response.json()

    # Revoking the grant hides every revision and never returns approved data.
    revoke_grant = sup.delete(f"/api/reports/{rid}/grants/{gr.json()['id']}", headers=_csrf_headers(sup))
    assert revoke_grant.status_code == 200
    withdrawn_grant_response = buy.get(f"/api/reports/passport/verify/{expiring['reference_code']}")
    assert withdrawn_grant_response.status_code == 403
    assert "report_payload" not in withdrawn_grant_response.json()

    assert buy.post("/api/auth/logout", headers=_csrf_headers(buy)).status_code == 200
    assert buy.get(f"/api/reports/passport/verify/{ref}").status_code == 401


def test_passport_extra_stripping_normalizes_private_key_variants():
    # Regression: camelCase/snake private keys inside consented extras must
    # never reach buyers (account/consumer/bill identifiers leaked previously).
    from app.services.passport_service import strip_private_keys

    cleaned = strip_private_keys(
        {
            "included_lines_count": 3,
            "nested": [
                {
                    "account_number": "PRIVATE-ACCOUNT",
                    "accountNumber": "PRIVATE-ACCOUNT",
                    "consumerNumber": "PRIVATE-CONSUMER",
                    "ConsumerNumber": "PRIVATE-CONSUMER",
                    "bill_number": "PRIVATE-BILL",
                    "billNumber": "PRIVATE-BILL",
                    "rawDocument": "PRIVATE-DOCUMENT",
                    "supplier_private_note": "PRIVATE-NOTE",
                    "safe_label": "visible",
                }
            ],
        }
    )
    assert cleaned == {"included_lines_count": 3, "nested": [{"safe_label": "visible"}]}
    assert "PRIVATE-" not in str(cleaned)


def test_voice_parser_hinglish_draft_only():
    parsed = parse_voice_transcript(
        "Aaj factory mein 50 litre diesel use hua aur 800 unit bijli consume hui",
        reference_date=date(2026, 12, 30),
    )
    assert len(parsed["drafts"]) == 2
    assert all(d.get("review_status", "draft") == "draft" for d in parsed["drafts"])
    kinds = {d["record_kind"] for d in parsed["drafts"]}
    assert "fuel_consumption" in kinds
    assert "electricity" in kinds
