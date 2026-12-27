"""Alert handling and calibration changes.

An analyst closes an alert with a written rationale, or escalates it to a case. A case is closed only by a supervisor
who did not open it (four eyes). Changing a detector's calibration is a request a supervisor or compliance officer
approves, with the harness results attached. Every step goes to the audit chain, and ``restore`` rebuilds the state of
alerts and cases from it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from icp.core.approvals import ApprovalQueue, ApprovalRequest
from icp.core.audit import AuditLog
from icp.core.entitlements import PERMISSIONS, Principal, require
from icp.surveillance.detectors import Alert, Calibration

MIN_RATIONALE = 20
CLOSED = "closed: no concern"
OUTCOMES = ("no further action", "referred to compliance", "suspicious transaction and order report drafted")


class CaseError(Exception):
    pass


@dataclass
class Case:
    id: str
    alert_ids: list[str]
    opened_by: str
    rationale: str
    status: str = "open"
    outcome: str | None = None
    closed_by: str | None = None
    notes: list[tuple[str, str]] = field(default_factory=list)


class CaseManager:
    def __init__(self, alerts: list[Alert], audit: AuditLog) -> None:
        self.alerts = {a.id: a for a in alerts}
        self.status: dict[str, str] = dict.fromkeys(self.alerts, "open")
        self.cases: dict[str, Case] = {}
        self.audit = audit

    def restore(self) -> None:
        """Replay the audit chain, which already passed every check when it was written."""
        for e in self.audit:
            if e.action == "alert.closed":
                self.status[e.subject] = CLOSED
            elif e.action == "case.opened":
                alerts = list(e.details["alerts"])
                self.cases[e.subject] = Case(e.subject, alerts, e.actor, e.details["rationale"])
                self.status.update(dict.fromkeys(alerts, f"escalated: {e.subject}"))
            elif e.action == "case.note":
                self.cases[e.subject].notes.append((e.actor, e.details["text"]))
            elif e.action == "case.closed":
                case = self.cases[e.subject]
                case.status, case.outcome, case.closed_by = "closed", e.details["outcome"], e.actor

    @staticmethod
    def _rationale(text: str) -> str:
        if len(text.strip()) < MIN_RATIONALE:
            raise CaseError(f"a rationale of at least {MIN_RATIONALE} characters is required")
        return text.strip()

    def _open_alert(self, alert_id: str) -> Alert:
        if alert_id not in self.alerts:
            raise CaseError(f"unknown alert {alert_id}")
        if self.status[alert_id] != "open":
            raise CaseError(f"{alert_id} is already {self.status[alert_id]}")
        return self.alerts[alert_id]

    def close_alert(self, alert_id: str, analyst: Principal, rationale: str) -> None:
        require(analyst, "surveillance.work")
        reason = self._rationale(rationale)
        self._open_alert(alert_id)
        self.status[alert_id] = CLOSED
        self.audit.append(analyst.user, "alert.closed", alert_id, {"rationale": reason})

    def escalate(self, alert_ids: list[str], analyst: Principal, rationale: str) -> Case:
        require(analyst, "surveillance.work")
        reason = self._rationale(rationale)
        if not alert_ids:
            raise CaseError("a case needs at least one alert")
        for alert_id in alert_ids:
            self._open_alert(alert_id)
        case = Case(f"CASE-{len(self.cases) + 1:04d}", list(alert_ids), analyst.user, reason)
        self.cases[case.id] = case
        for alert_id in alert_ids:
            self.status[alert_id] = f"escalated: {case.id}"
        self.audit.append(analyst.user, "case.opened", case.id, {"alerts": alert_ids, "rationale": case.rationale})
        return case

    def note(self, case_id: str, user: Principal, text: str) -> None:
        require(user, "surveillance.work")
        self.cases[case_id].notes.append((user.user, text))
        self.audit.append(user.user, "case.note", case_id, {"text": text})

    def close_case(self, case_id: str, supervisor: Principal, outcome: str, rationale: str) -> Case:
        require(supervisor, "surveillance.close_escalated")
        case = self.cases.get(case_id)
        if case is None:
            raise CaseError(f"unknown case {case_id}")
        if case.status != "open":
            raise CaseError(f"{case_id} is already closed")
        if supervisor.user == case.opened_by:
            raise CaseError("the person who opened a case cannot close it (four eyes)")
        if outcome not in OUTCOMES:
            raise CaseError(f"outcome must be one of {OUTCOMES}")
        reason = self._rationale(rationale)
        case.status, case.outcome, case.closed_by = "closed", outcome, supervisor.user
        self.audit.append(supervisor.user, "case.closed", case_id, {"outcome": outcome, "rationale": reason})
        return case


class CalibrationChanges:
    KIND = "surveillance.calibration"

    def __init__(self, current: Calibration, approvals: ApprovalQueue) -> None:
        self.current, self.approvals = current, approvals
        approvals.on_approved(self.KIND, self._apply)

    def propose(
        self, changes: dict[str, dict[str, float]], maker: Principal, reason: str, evidence: dict[str, Any]
    ) -> ApprovalRequest:
        require(maker, "surveillance.work")
        unknown = [f"{d}.{k}" for d, params in changes.items() for k in params if k not in self.current.get(d, {})]
        if unknown:
            raise CaseError(f"unknown calibration parameters: {unknown}")
        return self.approvals.submit(
            self.KIND,
            {"changes": changes, "evidence": evidence},
            maker,
            reason,
            approver_roles=PERMISSIONS["surveillance.calibration.approve"],
        )

    def _apply(self, payload: dict[str, Any]) -> Calibration:
        for detector, params in payload["changes"].items():
            self.current[detector].update(params)
        return self.current
