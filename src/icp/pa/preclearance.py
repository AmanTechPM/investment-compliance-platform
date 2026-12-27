"""Pre-clearance of employees' personal trades.

An employee asks before trading; the service answers at once. Checks run in a fixed order: exempt instruments, new
issues, the restricted list (through ADRs and options to the issuer), instruments the code of ethics prohibits, the grey
and watch lists, the firm's own activity in the issuer, the employee's desk's activity, and the minimum holding period.

What the employee is told is deliberately coarse. The restricted list, prohibited instruments and the holding period
can be named, because the employee needs them to plan. The grey list, the watch list and the firm's own orders cannot:
each would leak confidential information, so every such denial reads the same. Compliance sees the real reasons.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from typing import Any

from icp.core.calendars import US_MARKET
from icp.core.entitlements import Principal, can
from icp.firm.model import AssetClass, ReferenceData
from icp.pretrade.lists import ListService

GENERIC = "Not approved at this time. Contact compliance if you have questions."
# Instruments that exist only in employees' accounts, not in the firm's reference data.
PA_ONLY: dict[str, tuple[str, str]] = {
    "SYN-ETF-1": ("Broad market index fund (synthetic)", "etf"),
    "SYN-GOVT-1": ("Government bond (synthetic)", "government bond"),
    "SYN-IPO-1": ("New issue of a synthetic company", "ipo"),
    **{
        f"SYN-STK-{i:02d}": (f"Listed company outside the firm's universe {i:02d} (synthetic)", "equity")
        for i in range(1, 16)
    },
}
EXEMPT_KINDS = ("etf", "government bond")
PROHIBITED = {AssetClass.OPTION: "options on single stocks", AssetClass.CDS: "credit default swaps",
              AssetClass.FUTURE: "futures", AssetClass.CONVERTIBLE: "convertible bonds"}  # fmt: skip
INVESTMENT_DESKS = ("us_equity", "eu_equity", "india_equity", "credit", "macro", "quant")


class Outcome(StrEnum):
    APPROVED = "approved"
    EXEMPT = "exempt"
    REVIEW = "pending review"
    DENIED = "denied"


@dataclass(frozen=True)
class Policy:
    name: str
    staged_and_working: bool = True  # deny while any fund has a staged or working order in the issuer
    executed_lookback_days: int = 3  # deny if any fund traded the issuer in the last N trading days
    desk_coverage_days: int = 30  # investment staff: deny issuers their own desk traded in the last N days (0: off)
    universe_ban: bool = False  # no trading at all in issuers the firm holds or trades
    holding_days: tuple[tuple[date, int], ...] = ((date(2000, 1, 1), 30), (date(2027, 1, 15), 60))
    look_forward_days: int = 7

    def holding_period(self, d: date) -> int:
        return max((v for since, v in self.holding_days if since <= d), default=30)


POLICIES = (
    Policy("lists only", staged_and_working=False, executed_lookback_days=0, desk_coverage_days=0),
    Policy("lists and firm activity", desk_coverage_days=0),
    Policy("lists, firm activity and desk coverage"),
    Policy("no trading in the firm's universe", universe_ban=True),
)
DEFAULT_POLICY = POLICIES[2]


@dataclass(frozen=True)
class Request:
    id: str
    ts: datetime
    employee: str
    account: str
    instrument_id: str
    side: str
    quantity: int


@dataclass(frozen=True)
class Decision:
    request: Request
    outcome: Outcome
    message: str
    reasons: tuple[tuple[str, str], ...]
    valid_until: datetime | None = None

    def view(self, who: Principal) -> dict[str, Any]:
        """The employee sees the outcome and a message; compliance also sees the rules and details."""
        out: dict[str, Any] = {"request": self.request.id, "outcome": self.outcome.value, "message": self.message}
        if self.valid_until:
            out["valid_until"] = self.valid_until.isoformat()
        if can(who, "pa.review"):
            out["reasons"] = [{"rule": r, "detail": d} for r, d in self.reasons]
        return out


@dataclass
class Activity:
    """The firm's own activity by issuer: orders staged or working (from the order system) and executions."""

    working: dict[str, list[tuple[datetime, datetime, str, str]]] = field(default_factory=lambda: defaultdict(list))
    executed: dict[str, list[tuple[date, str, str]]] = field(
        default_factory=lambda: defaultdict(list)
    )  # (day, fund, desk)

    def working_at(self, issuer: str, ts: datetime) -> list[tuple[datetime, datetime, str, str]]:
        return [w for w in self.working.get(issuer, []) if w[0] <= ts <= w[1]]

    def executed_between(self, issuer: str, start: date, end: date) -> list[tuple[date, str, str]]:
        rows = self.executed.get(issuer, [])
        days = [r[0] for r in rows]
        return rows[bisect_left(days, start) : bisect_right(days, end)]

    def finish(self) -> None:
        for rows in self.executed.values():
            rows.sort()


@dataclass
class Holdings:
    """Employees' lots, from their initial holdings report and their trades since."""

    lots: dict[tuple[str, str], list[tuple[date, int]]] = field(default_factory=lambda: defaultdict(list))

    def add(self, employee: str, instrument_id: str, d: date, qty: int) -> None:
        self.lots[(employee, instrument_id)].append((d, qty))

    def bought_since(self, employee: str, instrument_id: str, since: date) -> int:
        return sum(q for d, q in self.lots.get((employee, instrument_id), []) if q > 0 and d > since)

    def sold_since(self, employee: str, instrument_id: str, since: date) -> int:
        return -sum(q for d, q in self.lots.get((employee, instrument_id), []) if q < 0 and d > since)

    def held(self, employee: str, instrument_id: str) -> int:
        return sum(q for _, q in self.lots.get((employee, instrument_id), []))


class PreClearance:
    def __init__(self, policy: Policy, ref: ReferenceData, lists: ListService, activity: Activity,
                 holdings: Holdings, desks: dict[str, str]) -> None:  # fmt: skip
        self.policy, self.ref, self.lists, self.activity, self.holdings, self.desks = (
            policy,
            ref,
            lists,
            activity,
            holdings,
            desks,
        )
        self.universe = {i.issuer_id for i in ref.instruments.values() if i.issuer_id}

    def issuer_of(self, instrument_id: str) -> str | None:
        inst = self.ref.instruments.get(instrument_id)
        return inst.issuer_id if inst else None

    def decide(self, req: Request) -> Decision:
        d = req.ts.date()
        kind = PA_ONLY.get(req.instrument_id, ("", ""))[1]
        if kind in EXEMPT_KINDS:
            return Decision(req, Outcome.EXEMPT, "No pre-clearance needed for this instrument.", (("exempt", kind),))
        if kind == "ipo":
            return Decision(
                req, Outcome.REVIEW, "Pending compliance review.", (("new issue", "needs the CCO's prior approval"),)
            )
        issuer = self.issuer_of(req.instrument_id)
        if issuer is None and kind != "equity":
            return Decision(
                req, Outcome.REVIEW, "Pending compliance review.", (("unknown instrument", req.instrument_id),)
            )
        if issuer is None:  # a company the firm neither covers nor trades: only the holding period applies
            return self._holding(req) or self._approve(req)
        inst = self.ref.instruments[req.instrument_id]
        entry = self.lists.active("restricted", issuer, d)
        if entry is not None:
            name = self.ref.issuers[issuer].name
            return Decision(req, Outcome.DENIED, f"Not approved: {name} is on the restricted list.",
                            (("restricted list", f"{entry.id} via {inst.asset_class.value} {inst.symbol}"),))  # fmt: skip
        if inst.asset_class in PROHIBITED:
            return Decision(req, Outcome.DENIED, f"Not permitted by the code of ethics: {PROHIBITED[inst.asset_class]}.",
                            (("prohibited instrument", inst.asset_class.value),))  # fmt: skip
        if req.side == "sell" and self.holdings.held(req.employee, req.instrument_id) < req.quantity:
            return Decision(req, Outcome.DENIED, "Not permitted by the code of ethics: short sales.",
                            (("prohibited instrument", "short sale in a personal account"),))  # fmt: skip
        reasons: list[tuple[str, str]] = []
        grey = self.lists.active("grey", issuer, d)
        if grey is not None:
            reasons.append(("grey list", grey.id))
        watch = self.lists.active("watch", issuer, d)
        if watch is not None:
            reasons.append(("watch list", f"{watch.id}: denied while the event is pending"))
        p = self.policy
        if p.universe_ban and issuer in self.universe:
            reasons.append(("firm universe", "the firm can invest in this issuer"))
        if p.staged_and_working:
            for start, _, fund, side in self.activity.working_at(issuer, req.ts):
                reasons.append(("firm order working", f"{fund} {side} order staged or working since {start:%H:%M}"))
                break
        if p.executed_lookback_days:
            since = US_MARKET.business_days(d - timedelta(days=14), d)[-p.executed_lookback_days - 1]
            recent = self.activity.executed_between(issuer, since, d)
            if recent:
                reasons.append(("firm traded recently", f"{recent[-1][1]} traded on {recent[-1][0]}"))
        desk = self.desks.get(req.employee, "")
        if p.desk_coverage_days and desk in INVESTMENT_DESKS:
            mine = [
                r
                for r in self.activity.executed_between(issuer, d - timedelta(days=p.desk_coverage_days), d)
                if r[2] == desk
            ]
            if mine:
                reasons.append(("desk coverage", f"the {desk} desk traded this issuer on {mine[-1][0]}"))
        if reasons:
            return Decision(req, Outcome.DENIED, GENERIC, tuple(reasons))
        return self._holding(req) or self._approve(req)

    def _holding(self, req: Request) -> Decision | None:
        d = req.ts.date()
        holding = self.policy.holding_period(d)
        since = d - timedelta(days=holding)
        held, recent = (
            self.holdings.held(req.employee, req.instrument_id),
            self.holdings.bought_since(req.employee, req.instrument_id, since),
        )
        if req.side == "sell" and held - recent < req.quantity:
            return Decision(req, Outcome.DENIED, f"Not approved: the minimum holding period is {holding} days.",
                            (("holding period", f"bought within the last {holding} days"),))  # fmt: skip
        if req.side == "buy" and self.holdings.sold_since(req.employee, req.instrument_id, since):
            return Decision(req, Outcome.DENIED, f"Not approved: the minimum holding period is {holding} days.",
                            (("holding period", f"sold within the last {holding} days"),))  # fmt: skip
        return None

    def _approve(self, req: Request) -> Decision:
        until = datetime.combine(req.ts.date(), time(23, 59), tzinfo=req.ts.tzinfo)
        return Decision(req, Outcome.APPROVED, f"Approved for up to {req.quantity:,} until 23:59 today.", (), until)
