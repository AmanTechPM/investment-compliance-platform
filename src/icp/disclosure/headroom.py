"""Headroom: the disclosure monitor's view of a single order, for the pre-trade engine.

Before an order goes out, the engine asks what the order would do to each regime. Crossing a reporting threshold
is a warning (the trade is allowed; a filing becomes due). Crossing a legal holding limit, such as India's 10% limit
for a foreign portfolio investor group, or a futures position limit, is a block.
"""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Callable
from datetime import date
from fractions import Fraction
from typing import TYPE_CHECKING

from icp.core.calendars import EU_MARKET, UK_MARKET
from icp.disclosure.monitor import FIRM, DisclosureMonitor
from icp.disclosure.regimes import UK_NEW_REGIME, _band
from icp.firm.measures import long_shares, net_shares
from icp.firm.model import Instrument, Market
from icp.pretrade.engine import HeadroomHit

if TYPE_CHECKING:
    from icp.scenario import Scenario

QtyFn = Callable[[str, str], int]


class DisclosureHeadroom:
    def __init__(
        self, monitor: DisclosureMonitor, sast_disclosed: dict[tuple[str, str], list[tuple[date, Fraction | None]]]
    ) -> None:
        self.monitor = monitor
        self.ref = monitor.ref
        self._sast = sast_disclosed

    @classmethod
    def from_scenario(cls, scenario: Scenario) -> DisclosureHeadroom:
        monitor = DisclosureMonitor(scenario.ref, scenario.history, scenario.shares)
        return cls.from_monitor(monitor)

    @classmethod
    def from_monitor(cls, monitor: DisclosureMonitor) -> DisclosureHeadroom:
        """Replays the India takeover-code disclosures, so a check knows the last disclosed holding."""
        timeline: dict[tuple[str, str], list[tuple[date, Fraction | None]]] = {}
        run = monitor.run("reconciled")
        for group in (g for g in monitor.groups if g != FIRM):
            for iid, issuer in monitor.ref.issuers.items():
                if issuer.market is not Market.IN:
                    continue
                start = monitor.point("long", group, iid, None, "reconciled").pct
                timeline[(group, iid)] = [(date.min, start if start >= 5 else None)]
        for ob in run.obligations:
            if ob.regime == "India SAST":
                pct = Fraction(str(ob.pct))
                timeline[(ob.group, ob.issuer_id)].append((ob.event_date, pct if pct >= 5 else None))
        return cls(monitor, timeline)

    def last_disclosed(self, group: str, issuer_id: str, d: date) -> Fraction | None:
        events = self._sast.get((group, issuer_id), [(date.min, None)])
        i = bisect_left([e[0] for e in events], d) - 1  # the state before trading on ``d``
        return events[max(i, 0)][1]

    def _shares(self, issuer_id: str, funds: list[str], qty: QtyFn, measure: str) -> int:
        total = 0
        for inst in self.ref.instruments_of(issuer_id):
            for fund in funds:
                q = qty(fund, inst.id)
                if q:
                    total += long_shares(q, inst) if measure == "long" else net_shares(q, inst)
        return total

    def ownership_hits(self, issuer_id: str, fund_id: str, pre: QtyFn, post: QtyFn, d: date) -> list[HeadroomHit]:
        issuer = self.ref.issuers[issuer_id]
        so = self.monitor.denominator(issuer_id, d, "reconciled")
        hits: list[HeadroomHit] = []

        def pct(shares: int) -> Fraction:
            return Fraction(shares * 100, so)

        if issuer.market is Market.US:
            before, after = (self._shares(issuer_id, self.monitor.groups[FIRM], f, "long") for f in (pre, post))
            p0, p1 = pct(before), pct(after)
            if after > before and p0 <= 5 < p1:
                if issuer_id in self.monitor.config.control_intent:
                    msg = f"firm ownership of {issuer.name} would exceed 5% ({float(p1):.2f}%): 13D due within 5 SEC business days"
                else:
                    msg = f"firm ownership of {issuer.name} would exceed 5% ({float(p1):.2f}%): 13G due if still above 5% at quarter-end"
                hits.append(HeadroomHit("US 13D" if "13D" in msg else "US 13G", False, msg, {"post_pct": float(p1)}))
            if after > before and p0 <= 10 < p1 and issuer_id not in self.monitor.config.control_intent:
                hits.append(
                    HeadroomHit(
                        "US 13G",
                        False,
                        f"firm ownership of {issuer.name} would exceed 10% "
                        f"({float(p1):.2f}%): 13G due within 5 business days after month-end",
                    )
                )
        elif issuer.market in (Market.EU, Market.UK):
            before, after = (max(0, -self._shares(issuer_id, self.monitor.groups[FIRM], f, "net")) for f in (pre, post))
            floor = 1 if issuer.market is Market.EU else 2
            b0, b1 = _band(before, so, floor), _band(after, so, floor)
            if b0 != b1:
                cal = EU_MARKET if issuer.market is Market.EU else UK_MARKET
                cutoff = "23:59" if issuer.market is Market.UK and d >= UK_NEW_REGIME else "15:30"
                due = cal.add_business_days(d, 1)
                regime = "EU SSR" if issuer.market is Market.EU else "UK SSR"
                hits.append(
                    HeadroomHit(
                        regime,
                        False,
                        f"net short position in {issuer.name} would move from the "
                        f"{b0 / 10:.1f}% to the {b1 / 10:.1f}% band: notify by {cutoff} on {due}",
                        {"band_from": b0 / 10, "band_to": b1 / 10},
                    )
                )
        else:
            for group, funds in self.monitor.groups.items():
                if group == FIRM or fund_id not in funds:
                    continue
                before, after = (self._shares(issuer_id, funds, f, "long") for f in (pre, post))
                if after <= before:
                    continue
                p0, p1 = pct(before), pct(after)
                if p1 >= 10:
                    hits.append(
                        HeadroomHit(
                            "India FPI limit",
                            True,
                            f"investor group {group} would hold "
                            f"{float(p1):.2f}% of {issuer.name}: at or above the 10% limit",
                            {"post_pct": float(p1)},
                        )
                    )
                last = self.last_disclosed(group, issuer_id, d)
                if (last is None and p0 < 5 <= p1) or (last is not None and abs(p0 - last) <= 2 < abs(p1 - last)):
                    hits.append(
                        HeadroomHit(
                            "India SAST",
                            False,
                            f"investor group {group} would reach "
                            f"{float(p1):.2f}% of {issuer.name}: Regulation 29 disclosure within "
                            "2 working days",
                        )
                    )
        return hits

    def position_limit_hits(self, inst: Instrument, pre: QtyFn, post: QtyFn, d: date) -> list[HeadroomHit]:
        return self.monitor.limits.hits(inst, pre, post, d)
