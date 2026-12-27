"""Draft filings: the monitor prepares them, a compliance officer approves them, and nothing is submitted.

Each obligation becomes a draft with the fields its form needs, the drill-down behind the number, the deadline and
the source of the shares-outstanding figure. A compliance officer other than the analyst who prepared it approves the
draft (maker-checker). Submission to the regulator or exchange stays a manual step outside the platform.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from icp.core.approvals import ApprovalQueue, ApprovalRequest
from icp.core.entitlements import PERMISSIONS, Principal, require
from icp.disclosure.monitor import DisclosureMonitor
from icp.disclosure.regimes import Obligation

FORMS = {
    "US 13G": "Schedule 13G",
    "US 13D": "Schedule 13D",
    "EU SSR": "Net short position notification",
    "UK SSR": "Net short position notification",
    "India SAST": "Regulation 29 disclosure",
    "India FPI limit": "Internal escalation: divest or reclassify as FDI",
    "Position limits": "Internal escalation: reduce the position",
}

LABELS = {"isin": "ISIN", "shares_outstanding_source": "Shares outstanding from"}


@dataclass
class DraftFiling:
    id: str
    form: str
    obligation: Obligation
    fields: dict[str, Any]
    breakdown: list[dict[str, Any]]
    status: str = "draft"
    approval_id: str | None = None
    history: list[tuple[str, str]] = field(default_factory=list)

    @property
    def deadline(self) -> datetime:
        return self.obligation.deadline

    def render(self) -> str:
        lines = [f"DRAFT - {self.form} - not submitted", f"Deadline: {self.deadline:%Y-%m-%d %H:%M %Z}"]
        lines += [
            f"{LABELS.get(k, k.replace('_', ' ').capitalize())}: {v:,}"
            if isinstance(v, int)
            else f"{LABELS.get(k, k.replace('_', ' ').capitalize())}: {v}"
            for k, v in self.fields.items()
        ]
        lines.append("Built from:")
        lines += [
            f"  {r['fund']} {r['instrument']} ({r['asset_class']}): {r['counted_shares']:,} shares"
            for r in self.breakdown
        ]
        return "\n".join(lines)


class FilingDesk:
    KIND = "disclosure.filing"

    def __init__(self, monitor: DisclosureMonitor, approvals: ApprovalQueue, source: str = "reconciled") -> None:
        self.monitor, self.approvals, self.source = monitor, approvals, source
        self.drafts: dict[str, DraftFiling] = {}
        approvals.on_approved(self.KIND, self._approved)

    def draft(self, ob: Obligation, preparer: Principal) -> DraftFiling:
        require(preparer, "disclosure.read")
        ref = self.monitor.ref
        measure = "net" if ob.regime in ("EU SSR", "UK SSR") else "long"
        breakdown = (
            []
            if ob.regime == "Position limits"
            else self.monitor.breakdown(ob.issuer_id, ob.group, ob.event_date, measure)
        )
        fields: dict[str, Any] = {
            "reporting_group": ob.group,
            "event_date": ob.event_date.isoformat(),
            "reason": ob.detail,
        }
        if ob.regime != "Position limits":
            issuer = ref.issuers[ob.issuer_id]
            so = self.monitor.denominator(ob.issuer_id, ob.event_date, self.source)
            counted = sum(r["counted_shares"] for r in breakdown)
            fields |= {
                "issuer": issuer.name,
                "isin": ref.equity_of(ob.issuer_id).id,
                "shares_counted": abs(counted),
                "shares_outstanding": so,
                "shares_outstanding_source": self.source,
                "percent_of_class": f"{abs(counted) / so * 100:.2f}%",
            }
            if ob.regime in ("EU SSR", "UK SSR"):
                fields["net_short_position"] = fields.pop("percent_of_class")
        else:
            fields |= {"commodity": ob.issuer_id, "position": f"{ob.pct:,.0f} contracts"}
        draft = DraftFiling(f"DRF-{len(self.drafts) + 1:04d}", FORMS[ob.regime], ob, fields, breakdown)
        draft.history.append((preparer.user, "drafted"))
        self.drafts[draft.id] = draft
        return draft

    def submit(self, draft_id: str, preparer: Principal, reason: str) -> ApprovalRequest:
        require(preparer, "disclosure.read")
        draft = self.drafts[draft_id]
        request = self.approvals.submit(
            self.KIND, {"draft_id": draft_id}, preparer, reason, approver_roles=PERMISSIONS["disclosure.filing.approve"]
        )
        draft.status, draft.approval_id = "awaiting approval", request.id
        draft.history.append((preparer.user, "submitted for approval"))
        return request

    def _approved(self, payload: dict[str, Any]) -> str:
        draft = self.drafts[payload["draft_id"]]
        draft.status = "approved: ready to file manually"
        draft.history.append(("platform", "approved"))
        return draft.id
