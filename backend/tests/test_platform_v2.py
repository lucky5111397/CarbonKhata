"""Integration and regression tests for CarbonKhata v2 platform capabilities.

Uses an isolated temporary SQLite database and never touches backend/.data/carbonkhata.db.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import ConfigurationError, load_settings, reset_settings_cache
from app.db.base import Base
from app.db.session import configure_engine, dispose_engine
from app.services.report_service import (
    BUYER_ALLOWED_FIELDS,
    ReportTransitionError,
    build_buyer_report_payload,
    filter_buyer_allowlist,
    validate_report_transition,
)
from app.services.tally_importer import TallyImportError, import_tally_xml
from app.services.tariff_service import decompose_electricity_bill


@pytest.fixture()
def isolated_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_carbonkhata.db"
    storage_dir = tmp_path / "private_uploads"
    secret_file = tmp_path / ".session_secret"
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_MODE", "sqlite_dev")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.resolve().as_posix()}")
    monkeypatch.setenv("PRIVATE_STORAGE_DIR", str(storage_dir))
    monkeypatch.setenv("COOKIE_SECURE", "false")
    monkeypatch.setenv("SESSION_SECRET", "test-only-ephemeral-secret-value-for-pytest-1234567890")
    reset_settings_cache()

    engine = configure_engine(f"sqlite:///{db_file.resolve().as_posix()}")
    import app.db.models  # noqa: F401 - register all SQLAlchemy tables before create_all
    Base.metadata.create_all(bind=engine)

    # Import app after env configuration so routes bind to the isolated DB.
    from app.main import app

    client = TestClient(app)
    try:
        yield client
    finally:
        client.close()
        dispose_engine()
        reset_settings_cache()
        if secret_file.exists():
            secret_file.unlink()


def _get_csrf(client: TestClient) -> str:
    res = client.get("/api/auth/csrf")
    assert res.status_code == 200
    return res.json()["csrf_token"]


def test_signed_out_chat_keeps_cloud_disabled(isolated_client: TestClient, monkeypatch: pytest.MonkeyPatch):
    from app.services import chat_engine

    def unexpected_cloud_call(*args, **kwargs):
        pytest.fail("Signed-out chat must use the local advisor")

    monkeypatch.setattr(chat_engine, "generate_text", unexpected_cloud_call)
    response = isolated_client.post(
        "/api/chat",
        json={"messages": [{"role": "user", "content": "What is Scope 2?"}], "allow_fallback": True},
    )
    assert response.status_code == 200
    assert response.json()["external_api_called"] is False


def test_auth_csrf_signup_login_logout_flow(isolated_client: TestClient):
    csrf = _get_csrf(isolated_client)

    # Missing CSRF header must be rejected once CSRF cookie is set.
    bad = isolated_client.post(
        "/api/auth/signup",
        json={
            "email": "owner@example.com",
            "password": "StrongPassword!123",
            "full_name": "Test Owner",
            "org_name": "Test Foundry",
            "facility_name": "Plant A",
        },
    )
    assert bad.status_code == 403

    # Valid signup succeeds and issues session cookies.
    signup = isolated_client.post(
        "/api/auth/signup",
        headers={"X-CSRF-Token": csrf},
        json={
            "email": "owner@example.com",
            "password": "StrongPassword!123",
            "full_name": "Test Owner",
            "org_name": "Test Foundry",
            "facility_name": "Plant A",
        },
    )
    assert signup.status_code == 201, signup.text
    me = signup.json()
    assert me["role"] == "owner"
    assert me["active_org"]["name"] == "Test Foundry"

    # A second tab requesting the API-origin token must not invalidate the first.
    session_csrf = isolated_client.cookies.get("ck_csrf")
    assert _get_csrf(isolated_client) == session_csrf
    assert _get_csrf(isolated_client) == session_csrf

    # Logout revokes session server-side.
    out = isolated_client.post("/api/auth/logout", headers={"X-CSRF-Token": session_csrf})
    assert out.status_code == 200
    assert isolated_client.get("/api/auth/me").status_code == 401

    # Wrong password rejected.
    csrf2 = _get_csrf(isolated_client)
    bad_login = isolated_client.post(
        "/api/auth/login",
        headers={"X-CSRF-Token": csrf2},
        json={"email": "owner@example.com", "password": "WrongPassword!999"},
    )
    assert bad_login.status_code == 401

    # Correct password signs back in.
    good_login = isolated_client.post(
        "/api/auth/login",
        headers={"X-CSRF-Token": csrf2},
        json={"email": "owner@example.com", "password": "StrongPassword!123"},
    )
    assert good_login.status_code == 200
    assert good_login.json()["user"]["email"] == "owner@example.com"


def test_demo_sandbox_exact_ledger_totals_and_duplicate_exclusion(isolated_client: TestClient):
    csrf = _get_csrf(isolated_client)
    enter = isolated_client.post("/api/auth/demo/enter", headers={"X-CSRF-Token": csrf})
    assert enter.status_code == 200, enter.text
    data = enter.json()
    assert data["active_org"]["name"] == "Kanpur Metal Works"
    assert data["active_org"]["is_demo_sandbox"] is True
    fac_id = data["active_facility"]["id"]

    calc_res = isolated_client.get(f"/api/ledger/calculate?facility_id={fac_id}")
    assert calc_res.status_code == 200
    calc = calc_res.json()
    # Active unique totals (duplicate S-17 excluded): 1.3 + 7.0 + 1.8 = 10.1 tCO2e.
    assert calc["scope1_tco2e"] == 1.3
    assert calc["scope2_tco2e"] == 7.0
    assert calc["scope3_tco2e"] == 1.8
    assert calc["total_tco2e"] == 10.1
    assert calc["raw_including_duplicates_tco2e"] > calc["total_tco2e"]
    assert calc["excluded_tco2e"] > 0

    # Trailing-slash-free GETs for factors and reports work via redirect following.
    assert isolated_client.get("/api/factors/").status_code == 200
    assert isolated_client.get("/api/reports/").status_code == 200
    chat_status = isolated_client.get("/api/chat/status")
    assert chat_status.status_code == 200
    assert chat_status.json()["status"] in {
        "manual_mode",
        "configured",
        "connected_last_request",
        "temporarily_unavailable",
    }


def test_buyer_report_allowlist_and_lifecycle_gates():
    calc = {
        "scope1_tco2e": 1.3,
        "scope2_tco2e": 7.0,
        "scope3_tco2e": 1.8,
        "total_tco2e": 10.1,
        "is_partial": False,
        "factor_versions_used": [{"version_tag": "Demo v1", "code": "grid_in"}],
        "inclusions": [],
        "exclusions": [{"reason": "exact_duplicate"}],
    }
    payload = build_buyer_report_payload(
        facility_label="Kanpur Main Plant",
        period_label="November 2026",
        calculation_result=calc,
        is_demo=True,
    )
    assert set(payload.keys()).issubset(BUYER_ALLOWED_FIELDS)
    assert "tariff" not in payload
    assert "budget" not in payload

    # Defense-in-depth: nested forbidden key must fail loudly.
    with pytest.raises(ValueError, match="Forbidden private key"):
        filter_buyer_allowlist(
            {
                "facility_label": "Plant",
                "inclusions_summary": {"tariff_inr": 8.0},
            }
        )

    # Operators cannot approve reports.
    with pytest.raises(ReportTransitionError):
        validate_report_transition(
            "ready_for_approval",
            "approved",
            actor_role="operator",
            is_explicit_owner_approval=True,
        )

    # Explicit owner approval succeeds.
    approved = validate_report_transition(
        "ready_for_approval",
        "approved",
        actor_role="owner",
        is_explicit_owner_approval=True,
    )
    assert approved["valid"] is True
    assert approved["new_status"] == "approved"


def test_tally_xml_rejects_xxe_and_separates_amount_from_quantity():
    xxe_payload = b"""<?xml version="1.0"?>
    <!DOCTYPE foo [ <!ENTITY xxe SYSTEM "file:///etc/passwd"> ]>
    <ENVELOPE><VOUCHER><PARTYLEDGERNAME>&xxe;</PARTYLEDGERNAME></VOUCHER></ENVELOPE>
    """
    with pytest.raises(TallyImportError) as exc_info:
        import_tally_xml(xxe_payload)
    assert exc_info.value.code == "unsafe_xml"

    amount_only_xml = b"""<?xml version="1.0"?>
    <ENVELOPE>
      <BODY>
        <DATA>
          <TALLYMESSAGE>
            <VOUCHER VCHTYPE="Purchase">
              <DATE>20261105</DATE>
              <VOUCHERNUMBER>PUR-101</VOUCHERNUMBER>
              <PARTYLEDGERNAME>State Discom Utility</PARTYLEDGERNAME>
              <ALLLEDGERENTRIES.LIST>
                <LEDGERNAME>Electricity Charges</LEDGERNAME>
                <AMOUNT>-45000.00</AMOUNT>
              </ALLLEDGERENTRIES.LIST>
            </VOUCHER>
          </TALLYMESSAGE>
        </DATA>
      </BODY>
    </ENVELOPE>
    """
    preview = import_tally_xml(amount_only_xml)
    assert len(preview.rows) == 1
    row = preview.rows[0]
    assert row.amount_inr is not None
    assert row.normalised_quantity is None
    assert row.needs_physical_quantity is True


def test_tariff_decomposition_zero_kwh_guard():
    zero_res = decompose_electricity_bill(0, total_bill_inr=10000)
    assert zero_res["energy_rate_per_kwh"] is None
    assert zero_res["all_in_effective_rate_per_kwh"] is None
    assert zero_res["warnings"]

    normal_res = decompose_electricity_bill(
        1000,
        energy_charge_inr=5100,
        fuel_surcharge_inr=2850,
        fixed_demand_charge_inr=2000,
        duty_tax_inr=1492.5,
        total_bill_inr=11442.5,
    )
    assert normal_res["energy_rate_per_kwh"] == 5.1
    assert normal_res["variable_rate_per_kwh"] == 7.95
    assert normal_res["all_in_effective_rate_per_kwh"] == 11.4425
    assert normal_res["warnings"] == []


def test_production_config_fails_closed(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DATABASE_MODE", "postgres")
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("SESSION_SECRET", "")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    reset_settings_cache()

    with pytest.raises(ConfigurationError):
        load_settings()

    reset_settings_cache()
