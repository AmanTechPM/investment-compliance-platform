"""Daily prices, valuation and shares outstanding.

Shares outstanding come from three sources: the truth (the issuer's own figures), vendor A (one business day behind
corporate actions, with one planted units error) and vendor B (ten business days behind, with one issuer biased 3%
high). The disclosure monitor's results are scored against the truth.
"""

from __future__ import annotations

import bisect
import math
import random
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta

from icp.core.calendars import US_SEC
from icp.firm.model import FX_TO_USD, AssetClass, CorporateAction, Instrument, ReferenceData
from icp.firm.reference import IssuerSeed

SOURCES = ("truth", "vendor_a", "vendor_b")
FUTURES_START_PRICE = 5.50


@dataclass
class PriceHistory:
    days: list[date]
    base: dict[str, float]
    closes: dict[str, list[float]]

    def close(self, instrument_id: str, d: date) -> float:
        """Close on the last trading day on or before ``d`` (the starting price before the first day)."""
        i = bisect.bisect_right(self.days, d) - 1
        return self.base[instrument_id] if i < 0 else self.closes[instrument_id][i]

    def close_before(self, instrument_id: str, d: date) -> float:
        """Close on the last trading day strictly before ``d``: the price pre-trade checks use during ``d``."""
        i = bisect.bisect_left(self.days, d) - 1
        return self.base[instrument_id] if i < 0 else self.closes[instrument_id][i]


EVENT_MOVE = 0.08  # the price move when a watch- or grey-list event becomes public


def simulate_prices(
    ref: ReferenceData,
    seeds: dict[str, IssuerSeed],
    days: list[date],
    seed: int,
    events: Iterable[tuple[str, date, int]] = (),
) -> PriceHistory:
    """Daily closes. ``events`` are (issuer, date, direction): the close on that date and after moves by 8%."""
    rng = random.Random(seed * 7919 + 1)
    base: dict[str, float] = {}
    closes: dict[str, list[float]] = {}
    equity_path: dict[str, list[float]] = {}
    for iid in ref.issuers:
        p0 = seeds[iid].price
        sigma = rng.uniform(0.008, 0.02)
        path, p = [], p0
        for _ in days:
            p *= math.exp(rng.gauss(0.0, sigma) - sigma * sigma / 2)
            path.append(round(p, 4))
        for issuer_id, when, direction in events:
            if issuer_id == iid and direction:
                factor = math.exp(direction * EVENT_MOVE)
                path = [round(v * factor, 4) if d >= when else v for v, d in zip(path, days, strict=True)]
        equity_path[iid] = path
        base[ref.equity_of(iid).id] = p0
        closes[ref.equity_of(iid).id] = path
    fut_path, f = [], FUTURES_START_PRICE
    for _ in days:
        f *= math.exp(rng.gauss(0.0, 0.012))
        fut_path.append(round(f, 4))
    for inst in ref.instruments.values():
        if inst.asset_class is AssetClass.EQUITY:
            continue
        if inst.asset_class is AssetClass.FUTURE:
            base[inst.id], closes[inst.id] = FUTURES_START_PRICE, fut_path
            continue
        assert inst.issuer_id is not None
        issuer = ref.issuers[inst.issuer_id]
        p0, path = seeds[issuer.id].price, equity_path[issuer.id]
        fx = FX_TO_USD[issuer.currency]
        unit = _unit_pricer(inst, p0, fx)
        base[inst.id] = round(unit(p0), 4)
        closes[inst.id] = [round(unit(s), 4) for s in path]
    return PriceHistory(days=list(days), base=base, closes=closes)


def _unit_pricer(inst: Instrument, p0: float, fx: float) -> Callable[[float], float]:
    if inst.asset_class is AssetClass.ADR:
        return lambda s: s * inst.shares_per_unit * fx
    if inst.asset_class is AssetClass.OPTION:
        strike = round(p0 * 1.05)
        if inst.option_type == "call":
            return lambda s: (max(s - strike, 0.0) + 0.06 * s) * inst.multiplier
        return lambda s: (max(strike - s, 0.0) + 0.06 * s) * inst.multiplier
    if inst.asset_class is AssetClass.CONVERTIBLE:
        return lambda s: max(500.0, 1000.0 * (1 + inst.delta * (s / p0 - 1)))
    return lambda s: 1.0  # CDS: valued per unit of notional


def unit_exposure_usd(inst: Instrument, prices: PriceHistory, d: date, ref: ReferenceData) -> float:
    """Gross economic exposure of one unit to its issuer, in USD (delta-adjusted for options)."""
    if inst.asset_class is AssetClass.OPTION:
        assert inst.underlying_id is not None
        under = prices.close_before(inst.underlying_id, d)
        return abs(inst.multiplier * inst.delta) * under * FX_TO_USD[inst.currency]
    if inst.asset_class is AssetClass.CDS:
        return 1.0
    if inst.asset_class is AssetClass.FUTURE:
        return prices.close_before(inst.id, d) * inst.multiplier
    return prices.close_before(inst.id, d) * FX_TO_USD[inst.currency]


def notional_usd(inst: Instrument, quantity: int, prices: PriceHistory, d: date) -> float:
    price = prices.close_before(inst.id, d)
    if inst.asset_class is AssetClass.CDS:
        return abs(quantity) * 1.0
    if inst.asset_class is AssetClass.FUTURE:
        return abs(quantity) * price * inst.multiplier
    return abs(quantity) * price * FX_TO_USD[inst.currency]


@dataclass
class SharesOutstanding:
    """Change points per source and issuer; ``value`` reads the figure a source showed on a given day."""

    feeds: dict[str, dict[str, list[tuple[date, int]]]] = field(default_factory=dict)
    actions: dict[str, list[CorporateAction]] = field(default_factory=dict)  # the corporate-actions calendar

    def value(self, issuer_id: str, d: date, source: str = "truth") -> int:
        points = self.feeds[source][issuer_id]
        i = bisect.bisect_right(points, (d, math.inf)) - 1
        return points[max(i, 0)][1]

    def calendar_adjusted(self, issuer_id: str, d: date, source: str) -> int:
        """A vendor's figure, corrected for corporate actions that were announced and have taken effect but that the
        vendor does not show yet (its figure is still the one from the day before the effective date)."""
        v = self.value(issuer_id, d, source)
        for ca in self.actions.get(issuer_id, ()):
            if ca.announced <= d and ca.effective <= d and v == self.value(issuer_id, ca.effective - ONE_DAY, source):
                v = v * ca.shares_after // ca.shares_before
        return v

    def changes(self, issuer_id: str, source: str = "truth") -> list[tuple[date, int]]:
        return list(self.feeds[source][issuer_id])


ORIGIN = date(2000, 1, 1)
ONE_DAY = timedelta(days=1)
VENDOR_A_ERROR = ("US33", date(2026, 9, 28), date(2026, 10, 5), 10)  # units error: x10 from 28 Sep until 5 Oct
VENDOR_B_BIAS = ("US36", 1.03)
VENDOR_A_LAG, VENDOR_B_LAG = 1, 10


def build_shares_outstanding(
    ref: ReferenceData, seeds: dict[str, IssuerSeed], actions: list[CorporateAction]
) -> SharesOutstanding:
    truth: dict[str, list[tuple[date, int]]] = {iid: [(ORIGIN, seeds[iid].shares)] for iid in ref.issuers}
    for ca in sorted(actions, key=lambda a: a.effective):
        truth[ca.issuer_id].append((ca.effective, ca.shares_after))
    vendor_a = {
        iid: [(US_SEC.add_business_days(d, VENDOR_A_LAG) if d != ORIGIN else d, s) for d, s in pts]
        for iid, pts in truth.items()
    }
    vendor_b = {
        iid: [(US_SEC.add_business_days(d, VENDOR_B_LAG) if d != ORIGIN else d, s) for d, s in pts]
        for iid, pts in truth.items()
    }
    iid, start, end, factor = VENDOR_A_ERROR
    right = truth[iid][-1][1]
    vendor_a[iid] = sorted([*vendor_a[iid], (start, right * factor), (end, right)])
    iid, bias = VENDOR_B_BIAS
    vendor_b[iid] = [(d, int(s * bias)) for d, s in vendor_b[iid]]
    calendar: dict[str, list[CorporateAction]] = {}
    for ca in actions:
        calendar.setdefault(ca.issuer_id, []).append(ca)
    return SharesOutstanding({"truth": truth, "vendor_a": vendor_a, "vendor_b": vendor_b}, calendar)


def reconciled_shares(
    shares: SharesOutstanding, issuer_id: str, d: date, tolerance: float = 0.005, calendar: bool = True
) -> int:
    """The "golden" figure: vendor A when the vendors agree, otherwise the lower (more conservative for ownership
    limits, since a smaller denominator gives a higher percentage). With ``calendar``, both vendors are first corrected
    for announced corporate actions they do not show yet."""
    if calendar:
        a, b = (shares.calendar_adjusted(issuer_id, d, src) for src in ("vendor_a", "vendor_b"))
    else:
        a, b = shares.value(issuer_id, d, "vendor_a"), shares.value(issuer_id, d, "vendor_b")
    return a if abs(a - b) <= tolerance * max(a, b) else min(a, b)
