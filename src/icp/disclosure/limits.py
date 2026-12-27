"""Futures position limits on aggregated accounts.

Positions in every account the firm controls are added up. Accounts run by an independent account controller are
left out, except in the spot month of a physically delivered contract, where they count too (17 CFR 150.4(b)(4)).
Three limits apply per commodity: the spot month, any single other month, and all months combined (net). The spot
month starts at the close of the trading day before the first notice day (here: the last business day of the month
before the contract month) and runs to expiry. The limit levels are synthetic; the structure follows the US federal
regime (CFTC, 17 CFR Part 150).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta

from icp.core.calendars import US_MARKET
from icp.disclosure.regimes import Obligation
from icp.firm.history import History
from icp.firm.model import AssetClass, Instrument, ReferenceData
from icp.pretrade.engine import HeadroomHit

QtyFn = Callable[[str, str], int]
GROUP = "firm (independent controllers excluded outside the spot month)"


@dataclass(frozen=True)
class LimitSpec:
    commodity: str
    spot_month: int
    single_month: int
    all_months: int
    warn_at: float = 0.8


SYNTHETIC_LIMITS = {"SWH": LimitSpec("SWH", spot_month=600, single_month=2_000, all_months=3_000)}


class PositionLimits:
    def __init__(self, ref: ReferenceData, limits: dict[str, LimitSpec] | None = None) -> None:
        self.ref = ref
        self.limits = limits or SYNTHETIC_LIMITS
        self.funds = [f.id for f in ref.funds.values() if "iac_exempt" not in f.flags]
        self.all_funds = list(ref.funds)
        self.contracts: dict[str, list[Instrument]] = {}
        for inst in ref.instruments.values():
            if inst.asset_class is AssetClass.FUTURE and inst.commodity:
                self.contracts.setdefault(inst.commodity, []).append(inst)

    @staticmethod
    def spot_month_start(inst: Instrument) -> date | None:
        """The trading day before the first notice day; end-of-day positions from then on are spot-month positions."""
        if inst.contract_month is None:
            return None
        first_notice = US_MARKET.roll_back(inst.contract_month - timedelta(days=1))
        return US_MARKET.roll_back(first_notice - timedelta(days=1))

    def in_spot_month(self, inst: Instrument, d: date) -> bool:
        start = self.spot_month_start(inst)
        return start is not None and inst.expiry is not None and start <= d <= inst.expiry

    def measures(self, commodity: str, qty: QtyFn, d: date) -> dict[str, tuple[int, int]]:
        """Each limit's (aggregated position, limit) on day ``d``."""
        spec = self.limits[commodity]
        contracts = self.contracts.get(commodity, [])
        per_contract = {c.id: sum(qty(f, c.id) for f in self.funds) for c in contracts}
        out = {"all months": (sum(per_contract.values()), spec.all_months)}
        for c in contracts:
            spot = self.in_spot_month(c, d)
            position = sum(qty(f, c.id) for f in self.all_funds) if spot else per_contract[c.id]
            out[f"{'spot month' if spot else 'single month'} {c.symbol}"] = (
                position,
                spec.spot_month if spot else spec.single_month,
            )
        return out

    def run(self, history: History) -> list[Obligation]:
        out: list[Obligation] = []
        for commodity in self.contracts:
            active: set[str] = set()
            for d in history.days:
                eod = history.eod[d]
                measures = self.measures(commodity, lambda f, i: eod.get((f, i), 0), d)  # noqa: B023 - used at once
                for name, (position, limit) in measures.items():
                    breached = abs(position) > limit
                    if breached and name not in active:
                        out.append(
                            Obligation(
                                "Position limits",
                                f"{name} limit breach",
                                commodity,
                                GROUP,
                                d,
                                US_MARKET.at(d, 23, 59),
                                float(position),
                                f"{abs(position):,} contracts against a limit of {limit:,}: reduce now",
                                hard_limit=True,
                            )
                        )
                        active.add(name)
                    elif not breached and name in active:
                        out.append(
                            Obligation(
                                "Position limits",
                                "breach resolved",
                                commodity,
                                GROUP,
                                d,
                                US_MARKET.at(d, 23, 59),
                                float(position),
                                f"{name} back within the limit",
                            )
                        )
                        active.discard(name)
        return out

    def hits(self, inst: Instrument, pre: QtyFn, post: QtyFn, d: date) -> list[HeadroomHit]:
        """Pre-trade: block an order that takes an aggregated position past a limit; warn when it nears one."""
        if inst.commodity not in self.limits:
            return []
        spec = self.limits[inst.commodity]
        before, after = self.measures(inst.commodity, pre, d), self.measures(inst.commodity, post, d)
        hits = []
        for name, (position, limit) in after.items():
            prior = before[name][0]
            if abs(position) <= abs(prior):
                continue
            if abs(position) > limit:
                hits.append(
                    HeadroomHit(
                        "Position limits",
                        True,
                        f"{name}: {abs(position):,} contracts would exceed the {limit:,} limit",
                        {"position": position, "limit": limit},
                    )
                )
            elif abs(position) >= spec.warn_at * limit > abs(prior):
                hits.append(
                    HeadroomHit(
                        "Position limits",
                        False,
                        f"{name}: {abs(position):,} contracts would pass {spec.warn_at:.0%} of the {limit:,} limit",
                        {"position": position},
                    )
                )
        return hits
