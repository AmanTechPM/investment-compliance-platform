from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient

from icp import cli
from icp.api.app import State, create_app
from icp.api.auth import AuthConfigError, AuthError, HeaderIdentity, TokenIdentity, identity_for, identity_from_env
from icp.core.audit import AuditChainError, AuditLog
from icp.core.entitlements import Principal, Role
from icp.surveillance import detectors

SECRET = "synthetic-secret-for-tests-only-0123456789"
OFFICER = Principal("dan", Role.COMPLIANCE_OFFICER)


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_a_token_carries_the_user_and_role() -> None:
    identity = TokenIdentity(SECRET)
    assert identity.identify(identity.issue(OFFICER), None, None) == OFFICER


def test_bad_tokens_are_refused() -> None:
    identity = TokenIdentity(SECRET)
    now = datetime.now(UTC)
    good = {
        "iss": "icp",
        "aud": "icp-api",
        "sub": "dan",
        "role": "auditor",
        "iat": now,
        "exp": now + timedelta(hours=1),
    }

    def signed(secret: str = SECRET, **changes: object) -> str:
        claims = {k: v for k, v in {**good, **changes}.items() if v is not None}
        return jwt.encode(claims, secret, algorithm="HS256")

    assert identity.identify(signed(), None, None).role is Role.AUDITOR
    unsigned = jwt.encode(good, None, algorithm="none")
    for token in (
        signed("x" * 40),
        signed(aud="other"),
        signed(iss="other"),
        signed(exp=None),
        signed(role=None),
        unsigned,
        "x",
    ):
        with pytest.raises(AuthError, match="not valid"):
            identity.identify(token, None, None)
    with pytest.raises(AuthError, match="expired"):
        identity.identify(identity.issue(OFFICER, minutes=5, now=now - timedelta(hours=1)), None, None)
    with pytest.raises(AuthError, match="unknown role"):
        identity.identify(signed(role="wizard"), None, None)
    with pytest.raises(AuthError, match="empty"):
        identity.identify(signed(sub=" "), None, None)
    with pytest.raises(ValueError, match="minutes"):
        identity.issue(OFFICER, minutes=0)


def test_configuration_fails_closed(monkeypatch) -> None:
    monkeypatch.delenv("ICP_AUTH_SECRET", raising=False)
    with pytest.raises(AuthConfigError, match="set ICP_AUTH_SECRET"):
        create_app()
    with pytest.raises(AuthConfigError, match="at least 32 bytes"):
        identity_from_env({"ICP_AUTH_SECRET": "short"})
    with pytest.raises(AuthConfigError, match="refusing to listen"):
        identity_for("0.0.0.0", {})
    assert isinstance(identity_for("127.0.0.1", {}), HeaderIdentity)
    assert isinstance(identity_for("127.0.0.1", {"ICP_AUTH_SECRET": SECRET}), TokenIdentity)


def test_headers_do_not_work_when_tokens_are_on(scenario, month) -> None:
    identity = TokenIdentity(SECRET)
    client = TestClient(create_app(State(scenario, month, []), identity))
    claimed = {"X-User": "mallory", "X-Role": "compliance_officer"}
    assert client.get("/lists/grey", headers=claimed).status_code == 401
    trader = identity.issue(Principal("t1", Role.TRADER))
    assert client.get("/lists/grey", headers=claimed | bearer(trader)).status_code == 403
    assert client.get("/lists/grey", headers=bearer(identity.issue(OFFICER))).status_code == 200


def test_token_and_serve_commands(monkeypatch, capsys) -> None:
    monkeypatch.setenv("ICP_AUTH_SECRET", SECRET)
    assert cli.main(["token", "--user", "dan", "--role", "compliance_officer"]) == 0
    assert TokenIdentity(SECRET).identify(capsys.readouterr().out.strip(), None, None) == OFFICER
    assert cli.main(["token", "--user", "dan", "--role", "auditor", "--minutes", "99999"]) == 1
    monkeypatch.delenv("ICP_AUTH_SECRET")
    assert cli.main(["token", "--user", "dan", "--role", "auditor"]) == 1
    assert cli.main(["serve", "--host", "0.0.0.0"]) == 1
    assert "refusing to listen" in capsys.readouterr().err
    served = {}
    monkeypatch.setattr("uvicorn.run", lambda app, host, port: served.update(app=app, host=host, port=port))
    assert cli.main(["serve", "--port", "8123"]) == 0
    assert served["port"] == 8123 and isinstance(served["app"].state.identity, HeaderIdentity)


def test_audit_file_survives_a_restart_and_shows_tampering(tmp_path) -> None:
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path=path)
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda i: log.append("ana", "note", f"N-{i}", {"n": i}), range(40)))
    assert log.verify() == 40 and AuditLog(path=path).verify() == 40
    AuditLog(path=path).append("dan", "note", "N-40")
    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 41
    changed = json.loads(lines[3]) | {"actor": "mallory"}
    path.write_text("\n".join([*lines[:3], json.dumps(changed), *lines[4:]]) + "\n", encoding="utf-8")
    with pytest.raises(AuditChainError, match="event 3"):
        AuditLog(path=path)
    path.write_text("\n".join(lines) + "\n" + lines[0][:40], encoding="utf-8")
    with pytest.raises(AuditChainError, match="line 42"):
        AuditLog(path=path)


def test_an_event_that_cannot_be_stored_is_not_accepted(tmp_path) -> None:
    log = AuditLog(path=tmp_path / "missing" / "audit.jsonl")
    with pytest.raises(FileNotFoundError):
        log.append("ana", "note", "N-1")
    assert len(log) == 0


def test_the_api_picks_up_where_it_left_off(scenario, month, tmp_path) -> None:
    path = tmp_path / "audit.jsonl"
    alerts = detectors.run(month).alerts()

    def start() -> TestClient:
        state = State(scenario, month, alerts, AuditLog(path=path))
        state.restore()
        return TestClient(create_app(state, HeaderIdentity()))

    def h(user: str, role: str) -> dict[str, str]:
        return {"X-User": user, "X-Role": role}

    order = {"fund": "GEF", "symbol": "EU07", "side": "buy", "quantity": 1000, "trade_date": "2026-08-19"}
    ask = {"account": "PA-02", "instrument": "US05", "side": "buy", "quantity": 10, "at": "2026-09-15T11:00:00"}
    ana, sam = h("ana", "surveillance_analyst"), h("sam", "surveillance_supervisor")
    why = "Reviewed against the order history"
    one, two, three = (a.id for a in alerts[:3])

    before = start()
    assert before.post("/pretrade/check", json=order, headers=h("t", "trader")).json()["order_id"] == "API-000001"
    decided = before.post("/pa/requests", json=ask, headers=h("emp-02", "employee")).json()
    before.post(f"/surveillance/alerts/{one}/close", json={"rationale": why}, headers=ana)
    for alert in (two, three):
        before.post("/surveillance/cases", json={"alert_ids": [alert], "rationale": why}, headers=ana)
    done = {"outcome": "no further action", "rationale": why}
    before.post("/surveillance/cases/CASE-0001/close", json=done, headers=sam)

    after = start()
    status = {a["id"]: a["status"] for a in after.get("/surveillance/alerts", headers=ana).json()}
    assert status[one] == "closed: no concern" and status[two] == "escalated: CASE-0001"
    assert after.post("/surveillance/cases/CASE-0001/close", json=done, headers=sam).status_code == 400
    assert after.post("/surveillance/cases/CASE-0002/close", json=done, headers=ana).status_code == 403
    assert after.post("/surveillance/cases/CASE-0002/close", json=done, headers=sam).json()["status"] == "closed"
    rid = decided["request"]
    assert after.get(f"/pa/requests/{rid}", headers=h("emp-02", "employee")).json() == decided
    assert after.get(f"/pa/requests/{rid}", headers=h("a", "compliance_analyst")).json()["reasons"]
    assert after.post("/pretrade/check", json=order, headers=h("t", "trader")).json()["order_id"] == "API-000002"
    assert after.get("/audit/verify", headers=h("aud", "auditor")).json()["valid"]
