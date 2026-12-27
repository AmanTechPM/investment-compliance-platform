from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from icp.api.app import State, create_app
from icp.api.auth import HeaderIdentity
from icp.surveillance import detectors
from icp.surveillance.cases import CaseManager


@pytest.fixture(scope="module")
def client(scenario, month) -> TestClient:
    state = State(scenario, month, detectors.run(month).alerts())
    state.cases = CaseManager(state.alerts, state.audit)
    return TestClient(create_app(state, HeaderIdentity()))


def h(user: str, role: str) -> dict[str, str]:
    return {"X-User": user, "X-Role": role}


def test_health_and_identity(client) -> None:
    assert client.get("/health").json()["data"] == "synthetic"
    assert client.get("/lists/restricted", headers=h("x", "wizard")).status_code == 401
    missing = client.get("/lists/restricted")
    assert missing.status_code == 401 and missing.headers["WWW-Authenticate"] == "Bearer"


def test_pretrade_views_differ_by_role(client) -> None:
    order = {"fund": "GEF", "symbol": "EU07", "side": "buy", "quantity": 1000, "trade_date": "2026-08-19"}
    trader = client.post("/pretrade/check", json=order, headers=h("t", "trader")).json()
    officer = client.post("/pretrade/check", json=order, headers=h("o", "compliance_officer")).json()
    assert trader["outcome"] == officer["outcome"] == "review"
    assert trader["results"][0]["rule"] is None and officer["results"][0]["rule"] == "FIRM-GREY"
    assert client.post("/pretrade/check", json=order, headers=h("a", "auditor")).status_code == 403
    assert client.post("/pretrade/check", json={**order, "symbol": "NOPE"}, headers=h("t", "trader")).status_code == 404
    assert (
        client.post("/pretrade/check", json={**order, "trade_date": "2026-08-22"}, headers=h("t", "trader")).status_code
        == 400
    )


def test_lists_and_disclosure(client) -> None:
    assert client.get("/lists/grey", headers=h("t", "trader")).status_code == 403
    assert [e["id"] for e in client.get("/lists/grey", headers=h("o", "compliance_officer")).json()] == ["GL-1"]
    assert client.get("/lists/pink", headers=h("o", "compliance_officer")).status_code == 404
    assert client.get("/disclosure/obligations", headers=h("t", "trader")).status_code == 403
    rows = client.get("/disclosure/obligations", headers=h("a", "compliance_analyst")).json()
    assert any(r["issuer"] == "US29" and r["cause"] == "corporate action" for r in rows)
    assert client.get("/disclosure/obligations?source=nope", headers=h("a", "compliance_analyst")).status_code == 400


def test_surveillance_workflow_and_audit(client) -> None:
    alerts = client.get("/surveillance/alerts?detector=crosses", headers=h("ana", "surveillance_analyst")).json()
    assert alerts and all(a["summary_checks_pass"] for a in alerts)
    assert client.get("/surveillance/alerts", headers=h("t", "trader")).status_code == 403
    first, second = alerts[0]["id"], alerts[1]["id"]
    closed = client.post(
        f"/surveillance/alerts/{first}/close",
        json={"rationale": "Cross at the mid within tolerance"},
        headers=h("ana", "surveillance_analyst"),
    )
    assert closed.json()["status"] == "closed: no concern"
    case = client.post(
        "/surveillance/cases",
        json={"alert_ids": [second], "rationale": "Price away from the mid"},
        headers=h("ana", "surveillance_analyst"),
    ).json()
    body = {"outcome": "referred to compliance", "rationale": "Value moved between funds; refer"}
    assert (
        client.post(
            f"/surveillance/cases/{case['case']}/close", json=body, headers=h("ana", "surveillance_supervisor")
        ).status_code
        == 400
    )
    assert (
        client.post(
            f"/surveillance/cases/{case['case']}/close", json=body, headers=h("sam", "surveillance_supervisor")
        ).json()["status"]
        == "closed"
    )
    assert client.get("/audit/verify", headers=h("t", "trader")).status_code == 403
    # two pre-trade checks from the test above, one alert closed, one case opened and closed
    assert client.get("/audit/verify", headers=h("aud", "auditor")).json() == {"events": 5, "valid": True}


def test_reporting_endpoints(client) -> None:
    assert client.get("/reporting/defects", headers=h("t", "trader")).status_code == 403
    body = client.get("/reporting/defects", headers=h("a", "compliance_analyst")).json()
    assert len(body["defects"]) == 8 and body["control_names"]["C7"].startswith("LEI renewal")
    draft = client.get("/reporting/notifications/D4", headers=h("o", "compliance_officer")).json()["draft"]
    assert draft.startswith("DRAFT") and "2026-11-02" in draft
    assert client.get("/reporting/notifications/D9", headers=h("o", "compliance_officer")).status_code == 404


def test_radar_register(client) -> None:
    assert client.get("/radar/register", headers=h("t", "trader")).status_code == 403
    rows = client.get("/radar/register", headers=h("s", "surveillance_analyst")).json()
    assert len(rows) == 16
    open_rows = client.get("/radar/register", params={"status": "open"}, headers=h("a", "compliance_analyst")).json()
    assert {r["thread"] for r in open_rows} == {"R02", "R10", "S01", "S03"}


def test_preclearance_requests_and_role_aware_views(client) -> None:
    emp = h("emp-02", "employee")
    ask = {"account": "PA-02", "instrument": "SYN-ETF-1", "side": "buy", "quantity": 10, "at": "2026-09-15T11:00:00"}
    assert client.post("/pa/requests", json=ask, headers=emp).json()["outcome"] == "exempt"
    restricted = client.post(
        "/pa/requests", json={**ask, "instrument": "US08", "at": "2026-09-09T10:15:00-04:00"}, headers=emp
    )
    assert restricted.json()["outcome"] == "denied" and "restricted list" in restricted.json()["message"]
    universe = client.post("/pa/requests", json={**ask, "instrument": "US05"}, headers=emp).json()
    assert "reasons" not in universe
    rid = universe["request"]
    assert client.get(f"/pa/requests/{rid}", headers=emp).json() == universe
    assert client.get(f"/pa/requests/{rid}", headers=h("emp-03", "employee")).status_code == 403
    assert "reasons" in client.get(f"/pa/requests/{rid}", headers=h("a", "compliance_analyst")).json()
    assert client.get("/pa/requests/NOPE", headers=emp).status_code == 404
    assert client.post("/pa/requests", json={**ask, "account": "PA-03"}, headers=emp).status_code == 400
    assert client.post("/pa/requests", json={**ask, "instrument": "NOPE"}, headers=emp).status_code == 404
    assert client.post("/pa/requests", json={**ask, "at": "2026-10-15T11:00:00"}, headers=emp).status_code == 400
