"""Positions and the firm's trading history.

The history is simulated day by day, and every order goes to the *live* pre-trade decision (the legacy engine in the
default scenario). Accepted orders fill at the day's close; rejected orders never trade. That is what makes the shadow
comparison in project 1 honest: the new engine sees exactly the orders and positions the live system saw, including
trades the live system should have stopped.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from itertools import pairwise
from zoneinfo import ZoneInfo

from icp.core.calendars import MARKET_CALENDARS, US_MARKET
from icp.core.ids import IdFactory
from icp.firm.market import PriceHistory, unit_exposure_usd
from icp.firm.model import AssetClass, Instrument, Locate, Order, ReferenceData, Side
from icp.firm.reference import PLANTED_ISSUERS, STORY_ISSUERS, IssuerSeed, Storyline

SESSIONS = {
    "US": ("America/New_York", time(9, 30), time(16, 0)),
    "UK": ("Europe/London", time(8, 0), time(16, 30)),
    "EU": ("Europe/Paris", time(9, 0), time(17, 30)),
    "IN": ("Asia/Kolkata", time(9, 15), time(15, 30)),
    "FUT": ("America/Chicago", time(8, 30), time(13, 15)),
}
BACKGROUND_ORDERS_PER_DAY = {"GEF": 34, "QNT": 44, "EOF": 10, "CRD": 8, "IN1": 6, "IN2": 5}
BACKGROUND_MAX_EXPOSURE = 0.04  # background trading never lifts one issuer above 4% of a fund's NAV
LOCATE_RATE = 0.9  # share of background short sales that arrive with a locate


class PositionBook:
    """Signed quantities per fund and instrument."""

    def __init__(self, positions: dict[tuple[str, str], int] | None = None) -> None:
        self._by_fund: dict[str, dict[str, int]] = {}
        for (fund, inst), qty in (positions or {}).items():
            self.apply(fund, inst, qty)

    def qty(self, fund_id: str, instrument_id: str) -> int:
        return self._by_fund.get(fund_id, {}).get(instrument_id, 0)

    def apply(self, fund_id: str, instrument_id: str, delta: int) -> None:
        holdings = self._by_fund.setdefault(fund_id, {})
        q = holdings.get(instrument_id, 0) + delta
        if q:
            holdings[instrument_id] = q
        else:
            holdings.pop(instrument_id, None)

    def fund_positions(self, fund_id: str) -> dict[str, int]:
        return self._by_fund.get(fund_id, {})

    def snapshot(self) -> dict[tuple[str, str], int]:
        return {(f, i): q for f, holdings in self._by_fund.items() for i, q in holdings.items()}

    def copy(self) -> PositionBook:
        return PositionBook(self.snapshot())


Decide = Callable[[Order, PositionBook, Sequence[Order]], bool]


@dataclass
class History:
    days: list[date]
    initial: dict[tuple[str, str], int]
    eod: dict[date, dict[tuple[str, str], int]]
    orders: list[Order]
    status: dict[str, str]  # order id -> "filled" or "rejected"
    locates: list[Locate] = field(default_factory=list)

    def book_before(self, d: date) -> PositionBook:
        """Positions at the end of the last trading day before ``d``."""
        prior = [x for x in self.days if x < d]
        return PositionBook(self.eod[prior[-1]] if prior else self.initial)

    def positions_on(self, d: date) -> dict[tuple[str, str], int]:
        prior = [x for x in self.days if x <= d]
        return self.eod[prior[-1]] if prior else self.initial

    def orders_by_day(self) -> dict[date, list[Order]]:
        out: dict[date, list[Order]] = {d: [] for d in self.days}
        for order in self.orders:
            out[order.trade_date].append(order)
        return out


def instrument_market(inst: Instrument, ref: ReferenceData) -> str:
    if inst.asset_class is AssetClass.FUTURE:
        return "FUT"
    if inst.asset_class is AssetClass.EQUITY:
        assert inst.issuer_id is not None
        return ref.issuers[inst.issuer_id].market.value
    return "US"  # ADRs, listed options, convertibles and CDS trade in the US session here


def market_open(d: date, market: str) -> bool:
    return (US_MARKET if market == "FUT" else MARKET_CALENDARS[market]).is_business_day(d)


def order_time(d: date, market: str, rng: random.Random, at: time | None = None) -> datetime:
    tz, open_, close = SESSIONS[market]
    start = datetime.combine(d, open_, tzinfo=ZoneInfo(tz))
    end = datetime.combine(d, close, tzinfo=ZoneInfo(tz))
    local = datetime.combine(d, at, tzinfo=ZoneInfo(tz)) if at else start + (end - start) * rng.uniform(0.02, 0.98)
    return local.astimezone(UTC).replace(microsecond=0)


def interpolate(waypoints: Sequence[tuple[date, float]], d: date) -> float:
    if d <= waypoints[0][0]:
        return waypoints[0][1]
    for (d0, v0), (d1, v1) in pairwise(waypoints):
        if d0 <= d <= d1:
            return v0 + (v1 - v0) * (d - d0).days / max((d1 - d0).days, 1)
    return waypoints[-1][1]


class _Simulator:
    def __init__(
        self,
        ref: ReferenceData,
        seeds: dict[str, IssuerSeed],
        prices: PriceHistory,
        stories: list[Storyline],
        restricted_on: Callable[[str, date], bool],
        seed: int,
        quick: bool,
    ) -> None:
        self.ref, self.seeds, self.prices, self.stories = ref, seeds, prices, stories
        self.restricted_on = restricted_on
        self.rng = random.Random(seed * 104729 + 3)
        self.ids = IdFactory()
        self.quick = quick
        self.locates: list[Locate] = []
        reserved = set(STORY_ISSUERS) | set(PLANTED_ISSUERS)
        self.tradable = {
            m: [iid for iid, iss in ref.issuers.items() if iss.market.value == m and iid not in reserved]
            for m in ("US", "UK", "EU", "IN")
        }

    # ------------------------------------------------------------------ helpers
    def desk_for(self, fund_id: str, market: str) -> str:
        fund = self.ref.funds[fund_id]
        for desk_id in fund.desks:
            if market in self.ref.desks[desk_id].markets:
                return desk_id
        return fund.desks[0]

    def order(
        self, d: date, fund_id: str, inst: Instrument, side: Side, qty: int, tag: str, at: time | None = None
    ) -> Order:
        market = instrument_market(inst, self.ref)
        lookup = inst.issuer_id and self.ref.issuers[inst.issuer_id].market.value
        desk_id = self.desk_for(fund_id, "FUT" if market == "FUT" else lookup or market)
        trader = self.rng.choice(self.ref.desks[desk_id].traders)
        order = Order(
            self.ids.next("ORD"),
            order_time(d, market, self.rng, at),
            d,
            fund_id,
            desk_id,
            trader,
            inst.id,
            side,
            qty,
            tag=tag,
        )
        return order

    def locate(self, order: Order) -> None:
        qty = -(-order.quantity // 10_000) * 10_000
        self.locates.append(
            Locate(
                self.ids.next("LOC"),
                order.fund_id,
                order.instrument_id,
                order.trade_date,
                qty,
                self.rng.choice(("lender-a", "lender-b", "lender-c")),
            )
        )

    def exposure(self, book: PositionBook, fund_id: str, issuer_id: str, d: date) -> float:
        return sum(
            abs(book.qty(fund_id, i.id)) * unit_exposure_usd(i, self.prices, d, self.ref)
            for i in self.ref.instruments_of(issuer_id)
        )

    def shares_for(self, inst: Instrument, notional: float, d: date) -> int:
        unit = unit_exposure_usd(inst, self.prices, d, self.ref)
        lot = {AssetClass.OPTION: 1, AssetClass.CONVERTIBLE: 10, AssetClass.CDS: 1_000_000}.get(inst.asset_class, 100)
        return max(lot, int(notional / unit / lot) * lot)

    # ------------------------------------------------------------------ initial positions
    def initial_positions(self) -> dict[tuple[str, str], int]:
        rng, ref = self.rng, self.ref
        book: dict[tuple[str, str], int] = {}
        d0 = self.prices.days[0]

        def hold(fund_id: str, iid: str, pct_nav: float, inst: Instrument | None = None) -> None:
            inst = inst or ref.equity_of(iid)
            qty = self.shares_for(inst, abs(pct_nav) * ref.funds[fund_id].nav_usd, d0)
            book[(fund_id, inst.id)] = qty if pct_nav > 0 else -qty

        plan = {
            "GEF": (("US", 26, 0.005, 0.035), ("UK", 6, 0.005, 0.03), ("EU", 8, 0.005, 0.03)),
            "QNT": (("US", 36, 0.002, 0.02),),
            "EOF": (("UK", 7, 0.015, 0.04), ("EU", 11, 0.015, 0.04)),
            "IN1": (("IN", 8, 0.02, 0.04),),
            "IN2": (("IN", 8, 0.02, 0.04),),
        }
        for fund_id, buckets in plan.items():
            for market, count, lo, hi in buckets:
                for iid in rng.sample(self.tradable[market], count):
                    hold(fund_id, iid, rng.uniform(lo, hi))
        for fund_id, count in (("GEF", 8), ("QNT", 15)):
            for iid in rng.sample(self.tradable["US"], count):
                if (fund_id, ref.equity_of(iid).id) not in book:
                    hold(fund_id, iid, -rng.uniform(0.002, 0.012))
        for iid in ("US01", "US02", "US14"):  # the credit fund's CDS book
            hold("CRD", iid, rng.uniform(0.025, 0.035), ref.instruments_of(iid)[-1])
        for iid in ("US12", "US13", "US15"):  # planted: the rule effective-date defect
            hold("CRD", iid, rng.uniform(0.025, 0.035))
        hold("GEF", "US03", 0.07)  # planted: two same-day orders (open orders)
        hold("EOF", "EU05", 0.08)  # planted: the rounding defect
        hold("GEF", "EU07", 0.02)  # planted: grey-list orders
        for story in self.stories:
            for fund_id, qty in self.story_targets(story, d0):
                book[(fund_id, story.instrument_id)] = qty
        return {k: v for k, v in book.items() if v}

    def story_targets(self, story: Storyline, d: date) -> list[tuple[str, int]]:
        total = interpolate(story.waypoints, d)
        out = []
        for fund_id, weight in story.funds:
            if story.kind == "futures":
                out.append((fund_id, round(total * weight)))
                continue
            issuer = self.ref.instruments[story.instrument_id].issuer_id
            assert issuer is not None
            qty = round(total / 100 * self.seeds[issuer].shares * weight / 100) * 100
            out.append((fund_id, -qty if story.kind == "short" else qty))
        return out

    # ------------------------------------------------------------------ daily order flow
    def storyline_orders(self, d: date, book: PositionBook) -> list[Order]:
        out = []
        for story in self.stories:
            inst = self.ref.instruments[story.instrument_id]
            if not market_open(d, instrument_market(inst, self.ref)):
                continue
            for fund_id, target in self.story_targets(story, d):
                delta = target - book.qty(fund_id, inst.id)
                if abs(delta) < (1 if story.kind == "futures" else 100):
                    continue
                if story.kind == "short":
                    side = Side.SHORT if delta < 0 else Side.COVER
                else:
                    side = Side.BUY if delta > 0 else Side.SELL
                order = self.order(d, fund_id, inst, side, abs(delta), f"{story.id} storyline")
                if side is Side.SHORT:
                    self.locate(order)
                out.append(order)
        return out

    def background_orders(self, d: date, book: PositionBook) -> list[Order]:
        rng, ref, out = self.rng, self.ref, []
        for fund_id, per_day in BACKGROUND_ORDERS_PER_DAY.items():
            fund = ref.funds[fund_id]
            for _ in range(max(1, per_day // 4) if self.quick else per_day):
                desk = ref.desks[rng.choice(fund.desks)]
                markets = [m for m in desk.markets if market_open(d, m)]
                if not markets:
                    continue
                market = rng.choice(markets)
                candidates = [i for i in self.tradable[market] if not self.restricted_on(i, d)]
                if fund_id == "CRD":
                    candidates = [i for i in ("US02", "US14") if not self.restricted_on(i, d)]
                iid = rng.choice(candidates)
                inst = self.pick_instrument(fund_id, iid)
                held = book.qty(fund_id, inst.id)
                exposure = self.exposure(book, fund_id, iid, d) / fund.nav_usd
                qty = self.shares_for(inst, fund.nav_usd * rng.uniform(0.0005, 0.004), d)
                can_short = fund_id in ("GEF", "QNT") and inst.asset_class is AssetClass.EQUITY
                if held > 0:
                    side = Side.SELL if exposure > BACKGROUND_MAX_EXPOSURE or rng.random() < 0.45 else Side.BUY
                    qty = min(qty, held) if side is Side.SELL else qty
                elif held < 0:
                    side = Side.COVER if exposure > BACKGROUND_MAX_EXPOSURE / 2 or rng.random() < 0.5 else Side.SHORT
                    qty = min(qty, -held) if side is Side.COVER else qty
                else:
                    side = Side.SHORT if can_short and rng.random() < 0.25 else Side.BUY
                if side in (Side.BUY, Side.SHORT) and exposure > BACKGROUND_MAX_EXPOSURE:
                    continue
                order = self.order(d, fund_id, inst, side, qty, "background")
                if side is Side.SHORT and rng.random() < LOCATE_RATE:
                    self.locate(order)
                out.append(order)
        return out

    def pick_instrument(self, fund_id: str, iid: str) -> Instrument:
        insts = self.ref.instruments_of(iid)
        by_class = {i.asset_class: i for i in insts}
        r = self.rng.random()
        if fund_id == "CRD":
            for cls, cut in ((AssetClass.CDS, 0.5), (AssetClass.CONVERTIBLE, 0.8)):
                if cls in by_class and r < cut:
                    return by_class[cls]
        if fund_id == "GEF" and AssetClass.ADR in by_class and r < 0.15:
            return by_class[AssetClass.ADR]
        if fund_id in ("GEF", "QNT") and AssetClass.OPTION in by_class and r < 0.08:
            return next(i for i in insts if i.option_type == "call")
        return by_class[AssetClass.EQUITY]

    def planted_orders(self, d: date, book: PositionBook, golden_shares: Callable[[str, date], int]) -> list[Order]:
        """Orders that exercise specific differences between the legacy and the new engine (see the PRD)."""
        ref, out = self.ref, []
        inst = {
            iid: ref.instruments_of(iid) for iid in ("UK05", "US08", "US20", "US01", "US03", "EU05", "EU07", "US36")
        }

        def first(iid: str, cls: AssetClass, option_type: str | None = None) -> Instrument:
            return next(
                i for i in inst[iid] if i.asset_class is cls and (option_type is None or i.option_type == option_type)
            )

        def to_nav(fund_id: str, iid: str, pct: float, exact: bool = False) -> int:
            fund = ref.funds[fund_id]
            unit = unit_exposure_usd(ref.equity_of(iid), self.prices, d, ref)
            gap = pct * fund.nav_usd - self.exposure(book, fund_id, iid, d)
            return int(gap / unit) if exact else max(100, int(gap / unit / 100) * 100)

        plan: dict[date, list[tuple[str, Instrument, Side, int, str, time | None]]] = {
            date(2026, 7, 15): [
                ("GEF", ref.equity_of("US20"), Side.BUY, 50_000, "restricted equity (both block)", None)
            ],
            date(2026, 8, 10): [
                ("GEF", first("UK05", AssetClass.ADR), Side.BUY, 200_000, "P1 restricted issuer via ADR", None)
            ],
            date(2026, 8, 11): [
                ("EOF", ref.equity_of("UK05"), Side.BUY, 400_000, "restricted equity (both block)", None)
            ],
            date(2026, 8, 12): [
                (
                    "QNT",
                    first("US08", AssetClass.OPTION, "call"),
                    Side.BUY,
                    300,
                    "P1 restricted issuer via option",
                    None,
                )
            ],
            date(2026, 8, 13): [
                ("CRD", first("US08", AssetClass.CDS), Side.BUY, 10_000_000, "P1 restricted issuer via CDS", None)
            ],
            date(2026, 8, 14): [
                (
                    "CRD",
                    first("US08", AssetClass.CONVERTIBLE),
                    Side.BUY,
                    2_000,
                    "P1 restricted issuer via convertible",
                    None,
                )
            ],
            date(2026, 8, 19): [("GEF", ref.equity_of("EU07"), Side.BUY, 120_000, "P6 grey list", None)],
            date(2026, 8, 26): [("EOF", ref.equity_of("EU07"), Side.BUY, 60_000, "P6 grey list", None)],
            date(2026, 8, 31): [
                ("GEF", ref.equity_of("US20"), Side.BUY, 50_000, "after the restriction ended (both pass)", None)
            ],
            date(2026, 9, 1): [("GEF", ref.equity_of("EU07"), Side.SELL, 50_000, "P6 grey list", None)],
        }
        for when, iid in ((date(2026, 8, 18), "US12"), (date(2026, 8, 20), "US13"), (date(2026, 8, 25), "US15")):
            plan[when] = [
                ("CRD", ref.equity_of(iid), Side.BUY, to_nav("CRD", iid, 0.06), "P5 rule effective date", None)
            ]
        if d == date(2026, 9, 15):
            unit = unit_exposure_usd(ref.equity_of("US01"), self.prices, d, ref)
            plan[d] = [
                ("GEF", ref.equity_of("US01"), Side.BUY, int(300e6 / unit / 100) * 100, "fat finger (both block)", None)
            ]
        if d == date(2026, 9, 22):
            first_qty = to_nav("GEF", "US03", 0.09)
            second_qty = (
                int(
                    0.016
                    * ref.funds["GEF"].nav_usd
                    / unit_exposure_usd(ref.equity_of("US03"), self.prices, d, ref)
                    / 100
                )
                * 100
            )
            plan[d] = [
                ("GEF", ref.equity_of("US03"), Side.BUY, first_qty, "P2 first order", time(10, 0)),
                ("GEF", ref.equity_of("US03"), Side.BUY, second_qty, "P2 open orders", time(14, 0)),
            ]
        if d == date(2026, 9, 24):
            plan[d] = [
                (
                    "EOF",
                    ref.equity_of("EU05"),
                    Side.BUY,
                    to_nav("EOF", "EU05", 0.10004, exact=True),
                    "P4 rounding",
                    None,
                )
            ]
        if d == date(2026, 10, 7):
            equity = ref.equity_of("US36")
            held = sum(book.qty(f, equity.id) for f in ref.funds)
            qty = int((0.1495 * golden_shares("US36", d) - held) / 100) * 100
            plan[d] = [("GEF", equity, Side.BUY, qty, "P3 shares-outstanding source", None)]
        for fund_id, instrument, side, qty, tag, at in plan.get(d, []):
            out.append(self.order(d, fund_id, instrument, side, qty, tag, at))
        return out


def simulate(
    ref: ReferenceData,
    seeds: dict[str, IssuerSeed],
    prices: PriceHistory,
    stories: list[Storyline],
    decide: Decide,
    *,
    restricted_on: Callable[[str, date], bool],
    golden_shares: Callable[[str, date], int],
    seed: int,
    quick: bool = False,
    on_locate: Callable[[Locate], None] | None = None,
) -> History:
    sim = _Simulator(ref, seeds, prices, stories, restricted_on, seed, quick)
    initial = sim.initial_positions()
    book = PositionBook(initial)
    eod: dict[date, dict[tuple[str, str], int]] = {}
    orders: list[Order] = []
    status: dict[str, str] = {}
    for d in prices.days:
        before = len(sim.locates)
        day = (
            sim.storyline_orders(d, book) + sim.background_orders(d, book) + sim.planted_orders(d, book, golden_shares)
        )
        for loc in sim.locates[before:]:
            if on_locate is not None:
                on_locate(loc)
        day.sort(key=lambda o: (o.ts, o.id))
        working: list[Order] = []
        for order in day:
            if decide(order, book, working):
                working.append(order)
                status[order.id] = "filled"
            else:
                status[order.id] = "rejected"
        for order in working:
            book.apply(order.fund_id, order.instrument_id, order.signed_quantity)
        eod[d] = book.snapshot()
        orders.extend(day)
    return History(list(prices.days), initial, eod, orders, status, sim.locates)


def trading_days(start: date, end: date) -> list[date]:
    return US_MARKET.business_days(start, end)


ONE_DAY = timedelta(days=1)
