"""The disclosure monitor: aggregate holdings, run every regime, and score the result against the truth.

Holdings are aggregated per regime: firm-wide (all funds of the manager) for the US and short-selling regimes, and
per investor group for India. Shares outstanding come from a chosen source. ``dual`` runs the regimes on both vendor
feeds and sends every obligation that depends on which vendor is right to a person, instead of guessing.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date

from icp.core.calendars import month_end
from icp.disclosure.limits import PositionLimits
from icp.disclosure.regimes import (
    IndiaFpiLimit,
    IndiaSast,
    Obligation,
    Point,
    Regime,
    Schedule13D,
    Schedule13G,
    eu_short_selling,
    uk_short_selling,
)
from icp.firm.history import History
from icp.firm.market import SharesOutstanding, reconciled_shares
from icp.firm.measures import long_shares, net_shares
from icp.firm.model import Market, ReferenceData

SOURCES = ("truth", "vendor_a", "vendor_b", "reconciled")
FIRM = "firm"


@dataclass(frozen=True)
class MonitorConfig:
    control_intent: frozenset[str] = frozenset({"US23"})  # issuers where the firm files 13D, not 13G
    material_change_pct: float = 1.0  # policy: a change of at least 1 percentage point is material
    tolerance: float = 0.005  # vendors "agree" when within 0.5% of each other
    calendar: bool = True  # correct vendor figures for announced corporate actions they do not show yet


@dataclass
class MonitorRun:
    source: str
    obligations: list[Obligation]
    reviews: list[dict] = field(default_factory=list)  # dual mode: obligations that depend on which vendor is right

    def by_regime(self) -> dict[str, int]:
        counts: dict[str, int] = defaultdict(int)
        for ob in self.obligations:
            counts[ob.regime] += 1
        return dict(counts)


class DisclosureMonitor:
    def __init__(
        self, ref: ReferenceData, history: History, shares: SharesOutstanding, config: MonitorConfig | None = None
    ) -> None:
        self.ref, self.history, self.shares = ref, history, shares
        self.config = config or MonitorConfig()
        self.groups: dict[str, list[str]] = {FIRM: list(ref.funds), **ref.investor_groups()}
        self._fund_groups: dict[str, list[str]] = defaultdict(list)
        for group, funds in self.groups.items():
            for fund in funds:
                self._fund_groups[fund].append(group)
        self._daily: dict[date, dict[tuple[str, str, str], int]] = {}
        self.limits = PositionLimits(ref)

    # ------------------------------------------------------------------ holdings
    def aggregate(self, positions: dict[tuple[str, str], int]) -> dict[tuple[str, str, str], int]:
        """(measure, group, issuer) -> shares, for one day's positions."""
        out: dict[tuple[str, str, str], int] = defaultdict(int)
        for (fund, inst_id), qty in positions.items():
            inst = self.ref.instruments[inst_id]
            if inst.issuer_id is None:
                continue
            lng, net = long_shares(qty, inst), net_shares(qty, inst)
            for group in self._fund_groups[fund]:
                if lng:
                    out[("long", group, inst.issuer_id)] += lng
                if net:
                    out[("net", group, inst.issuer_id)] += net
        return out

    def holdings_on(self, d: date | None) -> dict[tuple[str, str, str], int]:
        if d is None:
            return self.aggregate(self.history.initial)
        if d not in self._daily:
            self._daily[d] = self.aggregate(self.history.positions_on(d))
        return self._daily[d]

    def denominator(self, issuer_id: str, d: date, source: str) -> int:
        if source == "reconciled":
            return reconciled_shares(self.shares, issuer_id, d, self.config.tolerance, self.config.calendar)
        if source != "truth" and self.config.calendar:
            return self.shares.calendar_adjusted(issuer_id, d, source)
        return self.shares.value(issuer_id, d, source)

    def point(self, measure: str, group: str, issuer_id: str, d: date | None, source: str) -> Point:
        held = self.holdings_on(d).get(("long" if measure == "long" else "net", group, issuer_id), 0)
        shares = held if measure == "long" else max(0, -held)
        day = d or self.history.days[0]
        return Point(day, shares, self.denominator(issuer_id, day, source))

    def breakdown(self, issuer_id: str, group: str, d: date, measure: str = "long") -> list[dict]:
        """Drill-down: every position behind a group's holding, with its conversion into shares."""
        rows = []
        for (fund, inst_id), qty in sorted(self.history.positions_on(d).items()):
            inst = self.ref.instruments[inst_id]
            if inst.issuer_id != issuer_id or fund not in self.groups[group]:
                continue
            counted = long_shares(qty, inst) if measure == "long" else net_shares(qty, inst)
            if counted:
                rows.append(
                    {
                        "fund": fund,
                        "instrument": inst.symbol,
                        "asset_class": inst.asset_class.value,
                        "quantity": qty,
                        "shares_per_unit": inst.shares_per_unit,
                        "counted_shares": counted,
                    }
                )
        return rows

    # ------------------------------------------------------------------ regimes
    def regimes(self) -> list[tuple[Regime, list[str]]]:
        by_market: dict[Market, list[str]] = defaultdict(list)
        for iid, issuer in self.ref.issuers.items():
            by_market[issuer.market].append(iid)
        us = by_market[Market.US]
        control = [i for i in us if i in self.config.control_intent]
        passive = [i for i in us if i not in self.config.control_intent]
        mc = self.config.material_change_pct
        return [
            (Schedule13G(mc), passive),
            (Schedule13D(mc), control),
            (eu_short_selling(), by_market[Market.EU]),
            (uk_short_selling(), by_market[Market.UK]),
            (IndiaSast(), by_market[Market.IN]),
            (IndiaFpiLimit(), by_market[Market.IN]),
        ]

    def run(self, source: str = "truth") -> MonitorRun:
        if source == "dual":
            return self.run_dual()
        if source not in SOURCES:
            raise ValueError(f"unknown source {source!r}")
        days = self.history.days
        month_ends = sorted({month_end(d) for d in days})
        obligations: list[Obligation] = []
        for regime, issuers in self.regimes():
            groups = [FIRM] if regime.group_kind == "firm" else [g for g in self.groups if g != FIRM]
            measure = "long" if regime.measure == "long" else "net_short"
            for group in groups:
                for iid in issuers:
                    initial = self.point(measure, group, iid, None, source)
                    if isinstance(regime, Schedule13G):
                        series: Iterable[Point] = (
                            self._month_end_point(measure, group, iid, me, source) for me in month_ends
                        )
                    else:
                        series = (self.point(measure, group, iid, d, source) for d in days)
                    obligations.extend(regime.run(iid, group, initial, series))
        obligations.extend(self.limits.run(self.history))
        obligations.sort(key=lambda o: (o.event_date, o.regime, o.issuer_id, o.kind))
        return MonitorRun(source, obligations)

    def _month_end_point(self, measure: str, group: str, issuer_id: str, me: date, source: str) -> Point:
        held_day = max(d for d in self.history.days if d <= me)
        pt = self.point(measure, group, issuer_id, held_day, source)
        return Point(me, pt.shares, self.denominator(issuer_id, me, source))

    def run_dual(self) -> MonitorRun:
        a, b = self.run("vendor_a"), self.run("vendor_b")
        keys_a, keys_b = {o.key: o for o in a.obligations}, {o.key: o for o in b.obligations}
        confirmed = [o for k, o in keys_a.items() if k in keys_b]
        reviews = [
            {
                "obligation": o,
                "only_in": name,
                "vendor_a_shares": self.denominator(o.issuer_id, o.event_date, "vendor_a"),
                "vendor_b_shares": self.denominator(o.issuer_id, o.event_date, "vendor_b"),
            }
            for name, mine, other in (("vendor_a", keys_a, keys_b), ("vendor_b", keys_b, keys_a))
            for k, o in mine.items()
            if k not in other
        ]
        return MonitorRun("dual", sorted(confirmed, key=lambda o: (o.event_date, o.regime, o.issuer_id)), reviews)

    def data_exceptions(self) -> list[dict]:
        """Issuer-days on which the two vendors disagree by more than the tolerance."""
        out = []
        for d in self.history.days:
            for iid in self.ref.issuers:
                a, b = self.shares.value(iid, d, "vendor_a"), self.shares.value(iid, d, "vendor_b")
                if abs(a - b) > self.config.tolerance * max(a, b):
                    out.append({"issuer": iid, "day": d, "vendor_a": a, "vendor_b": b})
        return out


def score(truth: MonitorRun, candidate: MonitorRun) -> dict[str, list[Obligation]]:
    """Missed and false obligations of ``candidate`` against the truth. In dual mode, an obligation sent to review
    is neither missed nor false: a person decides it."""
    truth_keys = {o.key for o in truth.obligations}
    confirmed = {o.key: o for o in candidate.obligations}
    reviewed = {r["obligation"].key for r in candidate.reviews}
    return {
        "missed": [o for o in truth.obligations if o.key not in confirmed and o.key not in reviewed],
        "false": [o for k, o in confirmed.items() if k not in truth_keys],
    }
