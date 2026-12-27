"""HTTP API for the six products.

Callers are identified by a signed bearer token, or by plain headers when the server listens on this machine only (see
``icp.api.auth``). Every response is shaped by what the caller's role may see; the grey list in particular never
reaches a front-office user, not even as a rule name. Every pre-trade check, pre-clearance decision, alert and case
action goes to the audit chain. With ``ICP_AUDIT_FILE`` set, the chain is kept on disk and the state is rebuilt from it
when the server restarts.
"""

from __future__ import annotations

import os
import threading
from dataclasses import dataclass, field
from datetime import date, datetime, time
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi import Request as HttpRequest
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from icp import __version__
from icp.api.auth import AuthError, Identity, identity_from_env
from icp.core.approvals import ApprovalError
from icp.core.audit import AuditChainError, AuditLog
from icp.core.calendars import US_MARKET
from icp.core.entitlements import PermissionDenied, Principal, can, require
from icp.disclosure.monitor import DisclosureMonitor
from icp.firm.model import Order, Side
from icp.pa.preclearance import DEFAULT_POLICY, PA_ONLY, Decision, Holdings, PreClearance, Request
from icp.pa.preclearance import Outcome as PaOutcome
from icp.pa.replay import Month, build_month
from icp.radar.corpus import load_items
from icp.radar.extract import ReferenceExtractor
from icp.radar.triage import Radar, register
from icp.reporting import factory
from icp.reporting.transactions import DEFECTS
from icp.scenario import Scenario, build_scenario
from icp.surveillance import detectors
from icp.surveillance.cases import CaseError, CaseManager
from icp.surveillance.data import SurveillanceData
from icp.surveillance.simulate import simulate_month
from icp.surveillance.summaries import TemplateWriter, check, facts


@dataclass
class State:
    scenario: Scenario
    data: SurveillanceData
    alerts: list[detectors.Alert]
    audit: AuditLog = field(default_factory=AuditLog)
    cases: CaseManager | None = None
    orders: int = 0
    pa_decisions: dict[str, Decision] = field(default_factory=dict)
    lock: threading.RLock = field(default_factory=threading.RLock)
    _cache: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def build(cls, audit_file: str | Path | None = None) -> State:
        scenario = build_scenario()
        data = simulate_month(scenario)
        state = cls(scenario, data, detectors.run(data).alerts(), AuditLog(path=audit_file))
        state.restore()
        return state

    def restore(self) -> None:
        """Rebuild alerts, cases, order numbers and pre-clearance decisions from the audit chain."""
        self.cases = CaseManager(self.alerts, self.audit)
        self.cases.restore()
        self.orders = len(self.audit.find("pretrade.check"))
        for e in self.audit.find("pa.request"):
            d = e.details
            at = datetime.fromisoformat(d["at"])
            request = Request(e.subject, at, e.actor, d["account"], d["instrument"], d["side"], d["quantity"])
            reasons = tuple((rule, detail) for rule, detail in d["reasons"])
            until = datetime.fromisoformat(d["valid_until"]) if d["valid_until"] else None
            self.pa_decisions[e.subject] = Decision(request, PaOutcome(d["outcome"]), d["message"], reasons, until)

    def quarter(self) -> factory.QuarterRun:
        with self.lock:
            if "quarter" not in self._cache:
                self._cache["quarter"] = factory.run_quarter(self.scenario)
            return self._cache["quarter"]  # type: ignore[no-any-return]

    def register(self) -> list[dict[str, Any]]:
        with self.lock:
            if "register" not in self._cache:
                self._cache["register"] = register(Radar().run(load_items(), ReferenceExtractor())[1])
            return self._cache["register"]  # type: ignore[no-any-return]

    def pa(self) -> tuple[Month, PreClearance]:
        if "pa" not in self._cache:
            month = build_month(self.scenario, self.data)
            holdings = Holdings()
            for (employee, instrument), lots in month.holdings.lots.items():
                for d, qty in lots:
                    holdings.add(employee, instrument, d, qty)
            for t in month.trades:
                holdings.add(t.trader, t.instrument_id, t.ts.date(), t.quantity if t.side == "buy" else -t.quantity)
            service = PreClearance(
                DEFAULT_POLICY, self.scenario.ref, self.scenario.lists, month.activity, holdings, month.desks
            )
            self._cache["pa"] = (month, service)
        return self._cache["pa"]  # type: ignore[no-any-return]


class OrderIn(BaseModel):
    fund: str = Field(examples=["GEF"])
    symbol: str = Field(examples=["UK05.ADR"])
    side: Side
    quantity: int = Field(gt=0)
    trade_date: date = Field(examples=["2026-08-10"])


class Rationale(BaseModel):
    rationale: str


class Escalation(BaseModel):
    alert_ids: list[str]
    rationale: str


class Closure(BaseModel):
    outcome: str
    rationale: str


class PreClearanceIn(BaseModel):
    account: str = Field(examples=["PA-02"])
    instrument: str = Field(examples=["SYN-STK-02"], description="an instrument symbol or a personal-account-only id")
    side: Literal["buy", "sell"]
    quantity: int = Field(gt=0)
    at: datetime = Field(
        examples=["2026-09-15T11:00:00-04:00"], description="when the employee asks; New York time if no offset"
    )


_bearer = HTTPBearer(auto_error=False, description="A token from `icp token`, when ICP_AUTH_SECRET is set")


def principal(
    http: HttpRequest,
    token: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    x_user: Annotated[str | None, Header(description="Local use only")] = None,
    x_role: Annotated[str | None, Header(description="Local use only")] = None,
) -> Principal:
    identity: Identity = http.app.state.identity
    try:
        return identity.identify(token.credentials if token else None, x_user, x_role)
    except AuthError as exc:
        raise HTTPException(401, str(exc), headers={"WWW-Authenticate": "Bearer"}) from None


Caller = Annotated[Principal, Depends(principal)]


def create_app(state: State | None = None, identity: Identity | None = None) -> FastAPI:
    """The application. Without an identity provider it needs ``ICP_AUTH_SECRET``, and refuses to start if it is unset."""
    app = FastAPI(title="Investment compliance platform (synthetic data)", version=__version__)
    app.state.identity = identity or identity_from_env()
    holder: dict[str, State] = {}
    building = threading.Lock()

    def current() -> State:
        with building:
            if "state" not in holder:
                holder["state"] = state or State.build(os.environ.get("ICP_AUDIT_FILE") or None)
            return holder["state"]

    @app.exception_handler(PermissionDenied)
    async def denied(_: Any, exc: PermissionDenied) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=403)

    @app.exception_handler(CaseError)
    @app.exception_handler(ApprovalError)
    async def rejected(_: Any, exc: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=400)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "data": "synthetic"}

    @app.post("/pretrade/check")
    def pretrade_check(order: OrderIn, who: Caller) -> dict[str, Any]:
        require(who, "pretrade.check")
        s = current()
        inst = next((i for i in s.scenario.ref.instruments.values() if i.symbol == order.symbol), None)
        fund = s.scenario.ref.funds.get(order.fund)
        if inst is None or fund is None:
            raise HTTPException(404, "unknown fund or instrument")
        if order.trade_date not in s.scenario.history.days:
            raise HTTPException(400, "the synthetic market is open on trading days from 2026-07-01 to 2026-10-30")
        with s.lock:
            s.orders += 1
            o = Order(
                f"API-{s.orders:06d}",
                datetime.combine(order.trade_date, time(10)),
                order.trade_date,
                fund.id,
                fund.desks[0],
                who.user,
                inst.id,
                order.side,
                order.quantity,
            )
            decision = s.scenario.engine().check(o, s.scenario.history.book_before(order.trade_date))
            details = order.model_dump(mode="json") | {"outcome": decision.outcome.label, "rules": decision.rule_ids()}
            s.audit.append(who.user, "pretrade.check", o.id, details)
        return decision.view(who)

    @app.get("/lists/{name}")
    def list_entries(name: str, who: Caller, on: date | None = None) -> list[dict[str, Any]]:
        try:
            entries = current().scenario.lists.entries(name, who, on)
        except KeyError:
            raise HTTPException(404, f"no list called {name!r}") from None
        return [
            {"id": e.id, "issuer": e.issuer_id, "added": e.added, "removed": e.removed, "reason": e.reason}
            for e in entries
        ]

    @app.get("/disclosure/obligations")
    def obligations(who: Caller, source: str = "reconciled") -> list[dict[str, Any]]:
        require(who, "disclosure.read")
        s = current()
        try:
            run = DisclosureMonitor(s.scenario.ref, s.scenario.history, s.scenario.shares).run(source)
        except ValueError:
            raise HTTPException(400, f"unknown source {source!r}") from None
        return [
            {
                "date": o.event_date,
                "regime": o.regime,
                "kind": o.kind,
                "issuer": o.issuer_id,
                "group": o.group,
                "pct": o.pct,
                "deadline": o.deadline.isoformat(),
                "cause": o.cause,
                "detail": o.detail,
            }
            for o in run.obligations
        ]

    @app.get("/surveillance/alerts")
    def alerts(who: Caller, detector: str | None = None) -> list[dict[str, Any]]:
        require(who, "surveillance.work")
        s = current()
        assert s.cases is not None
        out = []
        for a in s.alerts:
            if detector and a.detector != detector:
                continue
            f = facts(a, s.data)
            summary = TemplateWriter().write(f)
            out.append(
                {
                    "id": a.id,
                    "detector": a.detector,
                    "account": a.candidate.account,
                    "instrument": f["instrument"],
                    "day": a.candidate.day,
                    "score": a.candidate.score,
                    "status": s.cases.status[a.id],
                    "summary": summary,
                    "summary_checks_pass": check(summary, f).passed,
                    "evidence": a.candidate.features,
                }
            )
        return out

    @app.post("/surveillance/alerts/{alert_id}/close")
    def close_alert(alert_id: str, body: Rationale, who: Caller) -> dict[str, str]:
        s = current()
        assert s.cases is not None
        with s.lock:
            s.cases.close_alert(alert_id, who, body.rationale)
        return {"alert": alert_id, "status": s.cases.status[alert_id]}

    @app.post("/surveillance/cases")
    def open_case(body: Escalation, who: Caller) -> dict[str, Any]:
        s = current()
        assert s.cases is not None
        with s.lock:
            case = s.cases.escalate(body.alert_ids, who, body.rationale)
        return {"case": case.id, "alerts": case.alert_ids, "status": case.status}

    @app.post("/surveillance/cases/{case_id}/close")
    def close_case(case_id: str, body: Closure, who: Caller) -> dict[str, Any]:
        s = current()
        assert s.cases is not None
        with s.lock:
            case = s.cases.close_case(case_id, who, body.outcome, body.rationale)
        return {"case": case.id, "status": case.status, "outcome": case.outcome, "closed_by": case.closed_by}

    @app.get("/reporting/defects")
    def reporting_defects(who: Caller) -> dict[str, Any]:
        require(who, "reporting.read")
        result = factory.evaluate(current().quarter())
        return {k: v for k, v in result.items() if k != "controls"} | {"control_names": result["controls"]}

    @app.get("/reporting/notifications/{defect_id}")
    def reporting_notification(defect_id: str, who: Caller, prepared: date = date(2026, 11, 2)) -> dict[str, str]:
        require(who, "reporting.read")
        if defect_id not in {d.id for d in DEFECTS}:
            raise HTTPException(404, f"no planted defect {defect_id!r}")
        return {"defect": defect_id, "draft": factory.notification(defect_id, current().quarter(), prepared)}

    @app.get("/radar/register")
    def radar_register(who: Caller, status: str | None = None) -> list[dict[str, Any]]:
        require(who, "radar.read")
        return [row for row in current().register() if status is None or row["status"] == status]

    @app.post("/pa/requests")
    def pa_request(body: PreClearanceIn, who: Caller) -> dict[str, Any]:
        require(who, "pa.request")
        s = current()
        with s.lock:
            month, service = s.pa()
        if body.account not in month.accounts.get(who.user, set()):
            raise HTTPException(400, f"{body.account} is not a declared account of {who.user}")
        symbols = {i.symbol: i.id for i in s.scenario.ref.instruments.values()}
        instrument = body.instrument if body.instrument in PA_ONLY else symbols.get(body.instrument)
        if instrument is None:
            raise HTTPException(404, f"unknown instrument {body.instrument!r}")
        at = body.at if body.at.tzinfo else US_MARKET.at(body.at.date(), body.at.hour, body.at.minute)
        if at.astimezone(US_MARKET.at(at.date(), 0).tzinfo).date() not in s.data.days:
            raise HTTPException(400, "the synthetic month runs on US trading days from 2026-09-01 to 2026-09-30")
        with s.lock:
            number = len(s.pa_decisions) + 1
            request = Request(f"API-PA-{number:05d}", at, who.user, body.account, instrument, body.side, body.quantity)
            decision = service.decide(request)
            details = {
                "account": body.account,
                "instrument": instrument,
                "side": body.side,
                "quantity": body.quantity,
                "at": at.isoformat(),
                "outcome": decision.outcome.value,
                "message": decision.message,
                "reasons": decision.reasons,
                "valid_until": decision.valid_until.isoformat() if decision.valid_until else None,
            }
            s.audit.append(who.user, "pa.request", request.id, details)
            s.pa_decisions[request.id] = decision
        return decision.view(who)

    @app.get("/pa/requests/{request_id}")
    def pa_decision(request_id: str, who: Caller) -> dict[str, Any]:
        decision = current().pa_decisions.get(request_id)
        if decision is None:
            raise HTTPException(404, f"no request {request_id!r}")
        if who.user != decision.request.employee and not can(who, "pa.review"):
            raise PermissionDenied(f"{who.user} ({who.role}) may not see another employee's request")
        return decision.view(who)

    @app.get("/audit/verify")
    def audit(who: Caller) -> dict[str, Any]:
        require(who, "audit.read")
        log = current().audit
        try:
            log.verify()
        except AuditChainError as exc:
            return {"events": len(log), "valid": False, "problem": str(exc)}
        return {"events": len(log), "valid": True}

    return app
