"""A month of intraday activity for surveillance (US equities, September 2026), with planted cases.

Prices follow the scenario's daily closes, so the month agrees with the rest of the firm. Normal activity includes
the things that make surveillance hard: a systematic fund that quotes both sides and cancels most of its orders,
occasional accidental self-matches between two of its strategies, an index rebalance with heavy closing-auction
volume, block orders, internal crosses at fair prices, and employees' own trading. Planted cases sit among them, some
clear and some deliberately close to the default thresholds.
"""

from __future__ import annotations

import math
import random
from dataclasses import replace
from datetime import date, datetime, timedelta

from icp.core.calendars import US_MARKET
from icp.scenario import Scenario
from icp.surveillance.data import Bar, Employee, Execution, OrderEvent, PlantedCase, SurveillanceData

UNIVERSE = tuple(f"US{n:02d}" for n in (1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 26, 31))
QUOTED = ("US02", "US04", "US09", "US14", "US17", "US26")
MINUTES = 390
SESSION = MINUTES * 60
TICK = 0.01
TURNOVER = 0.005  # daily volume as a share of shares outstanding
REBALANCE_DAY = date(2026, 9, 18)
ACCOUNTS = {"GEF": ("trader-us-1", "us_equity"), "QNT": ("quant-algo-1", "quant"), "CRD": ("trader-cr-1", "credit")}
EMPLOYEES = tuple(
    Employee(f"emp-{i:02d}", desk, role, f"PA-{i:02d}")
    for i, (desk, role) in enumerate(
        [
            ("us_equity", "portfolio manager"),
            ("us_equity", "trader"),
            ("us_equity", "analyst"),
            ("us_equity", "trader"),
            ("quant", "researcher"),
            ("quant", "developer"),
            ("credit", "analyst"),
            ("credit", "portfolio manager"),
            ("macro", "trader"),
            ("macro", "portfolio manager"),
            ("operations", "analyst"),
            ("operations", "analyst"),
        ],
        start=1,
    )
)
_W = [1 + 2.0 * math.exp(-k / 30) + 1.5 * math.exp(-(MINUTES - 1 - k) / 25) for k in range(MINUTES)]
PROFILE = [w / sum(_W) for w in _W]  # the U-shaped intraday volume curve


class _Sim:
    def __init__(self, scenario: Scenario, seed: int) -> None:
        self.sc, self.ref = scenario, scenario.ref
        self.rng = random.Random(seed * 104_729 + 11)
        self.days = [d for d in scenario.history.days if (d.year, d.month) == (2026, 9)]
        self.insts = [self.ref.equity_of(i).id for i in UNIVERSE]
        self.issuer_of = {self.ref.equity_of(i).id: i for i in UNIVERSE}
        self.inst_of = {i: self.ref.equity_of(i).id for i in UNIVERSE}
        self.adv = {
            inst: int(scenario.shares.value(self.issuer_of[inst], self.days[0]) * TURNOVER) for inst in self.insts
        }
        self.spread_bps = {inst: self.rng.uniform(3, 8) for inst in self.insts}
        self.n = 0
        self.orders: list[OrderEvent] = []
        self.execs: list[Execution] = []
        self.pa: list[Execution] = []
        self.bars: dict[tuple[str, date], list[Bar]] = {}
        self.auctions: dict[tuple[str, date], tuple[float, int]] = {}
        self.cases: list[PlantedCase] = []
        self.close_plans: dict[tuple[str, date], float] = {}
        self.parents: list[tuple[str, str]] = []  # (account, parent id) of block orders, for checks

    # ------------------------------------------------------------------ primitives
    def _id(self, prefix: str) -> str:
        self.n += 1
        return f"{prefix}{self.n:07d}"

    def at(self, d: date, seconds: float) -> datetime:
        return US_MARKET.at(d, 9, 30) + timedelta(seconds=seconds)

    def bar(self, inst: str, d: date, seconds: float) -> Bar:
        return self.bars[(inst, d)][min(max(int(seconds // 60), 0), MINUTES - 1)]

    def new(
        self,
        ts: datetime,
        parent: str,
        account: str,
        inst: str,
        side: str,
        qty: int,
        price: float | None,
        order_type: str = "limit",
        trader: str | None = None,
        desk: str | None = None,
    ) -> OrderEvent:
        default_trader, default_desk = ACCOUNTS[account]
        e = OrderEvent(
            self._id("E"),
            ts,
            "new",
            self._id("O"),
            parent,
            account,
            trader or default_trader,
            desk or default_desk,
            inst,
            side,
            qty,
            price,
            order_type,
        )
        self.orders.append(e)
        return e

    def cancel(self, ts: datetime, order: OrderEvent, qty: int) -> OrderEvent:
        e = replace(order, id=self._id("E"), ts=ts, kind="cancel", quantity=qty)
        self.orders.append(e)
        return e

    def fill(
        self, ts: datetime, order: OrderEvent, qty: int, price: float, liquidity: str, counterparty: str = "market"
    ) -> Execution:
        x = Execution(
            self._id("X"),
            ts,
            order.order_id,
            order.parent_id,
            order.account,
            order.trader,
            order.desk,
            order.instrument_id,
            order.side,
            qty,
            round(price, 2),
            liquidity,
            counterparty,
        )
        self.execs.append(x)
        return x

    # ------------------------------------------------------------------ market data
    def market(self) -> None:
        for inst in self.insts:
            for d in self.days:
                prev, close = self.sc.prices.close_before(inst, d), self.sc.prices.close(inst, d)
                self.bars[(inst, d)] = self._path(inst, d, prev, close, self.close_plans.get((inst, d), 0.0))
                volume = self.adv[inst] * 0.10 * (3 if d == REBALANCE_DAY else 1) * math.exp(self.rng.gauss(0, 0.2))
                self.auctions[(inst, d)] = (close, int(volume))

    def _path(self, inst: str, d: date, prev: float, close: float, impact: float) -> list[Bar]:
        rng = self.rng
        per_minute = max(0.006, abs(math.log(close / prev)) * 0.8 + 0.004) / math.sqrt(MINUTES)
        x0 = math.log(prev) + rng.gauss(0, 0.002)
        end = MINUTES - 10 if impact else MINUTES
        target = math.log(close * (1 - impact)) if impact else math.log(close)
        walk = [0.0]
        for _ in range(end):
            walk.append(walk[-1] + rng.gauss(0, per_minute))
        xs = [x0 + walk[k] + k / end * (target - x0 - walk[end]) for k in range(end + 1)]
        if impact:  # the last ten minutes climb to the close
            xs += [target + (math.log(close) - target) * k / 10 + rng.gauss(0, per_minute * 0.3) for k in range(1, 11)]
            xs[-1] = math.log(close)
        half = self.spread_bps[inst] / 2e4
        bars = []
        for k in range(MINUTES):
            mid = math.exp(xs[k + 1])
            bid = round(mid * (1 - half), 2)
            ask = round(max(mid * (1 + half), bid + TICK), 2)
            volume = int(self.adv[inst] * 0.9 * PROFILE[k] * math.exp(rng.gauss(0, 0.3)))
            bars.append(Bar(inst, self.at(d, 60 * k), bid, ask, round(mid, 4), volume))
        return bars

    # ------------------------------------------------------------------ normal activity
    def parent(
        self,
        d: date,
        inst: str,
        account: str,
        side: str,
        qty: int,
        start: float,
        duration: float,
        trader: str | None = None,
    ) -> tuple[str, list[str], datetime]:
        pid = self._id("P")
        n = max(3, int(duration / self.rng.uniform(60, 300)))
        ids: list[str] = []
        remaining, first = qty, None
        for i in range(n):
            t = start + i * duration / n + self.rng.uniform(0, 20)
            child = remaining if i == n - 1 else min(remaining, max(100, round(qty / n / 100) * 100))
            if child <= 0 or t >= SESSION - 90:
                break
            remaining -= child
            ids += self.child(d, inst, account, side, child, t, pid, trader)
            first = first or self.at(d, t)
        assert first is not None
        return pid, ids, first

    def child(
        self, d: date, inst: str, account: str, side: str, qty: int, t: float, pid: str, trader: str | None = None
    ) -> list[str]:
        bar = self.bar(inst, d, t)
        price = bar.bid if side == "buy" else bar.ask
        order = self.new(self.at(d, t), pid, account, inst, side, qty, price, trader=trader)
        ids = [order.id]
        if self.rng.random() < 0.7:
            ids.append(self.fill(self.at(d, t + self.rng.uniform(1, 60)), order, qty, price, "passive").id)
        else:
            part = qty // 200 * 100
            if part:
                ids.append(self.fill(self.at(d, t + self.rng.uniform(1, 30)), order, part, price, "passive").id)
            ids.append(self.cancel(self.at(d, t + self.rng.uniform(31, 80)), order, qty - part).id)
        return ids

    def algos(self, d: date, inst: str) -> None:
        if self.rng.random() >= 0.35:
            return
        account = "GEF" if self.rng.random() < 0.6 else "QNT"
        block = self.rng.random() < 0.15
        share = self.rng.uniform(0.10, 0.20) if block else self.rng.uniform(0.01, 0.06)
        qty = max(100, round(self.adv[inst] * share / 100) * 100)
        trader = self.rng.choice(("trader-us-1", "trader-us-2")) if account == "GEF" else None
        pid, _, _ = self.parent(
            d,
            inst,
            account,
            self.rng.choice(("buy", "sell")),
            qty,
            self.rng.uniform(300, SESSION - 7200),
            self.rng.uniform(1800, 5400),
            trader,
        )
        if block:
            self.parents.append((account, pid))

    def quoting(self, d: date, inst: str) -> None:
        """The systematic fund quotes both sides and cancels most orders: normal, and noisy for detectors."""
        n = self.rng.randint(60, 100)
        slot = (SESSION - 180) / n
        for i in range(n):
            t = 60 + i * slot + self.rng.uniform(0, slot * 0.3)
            bar = self.bar(inst, d, t)
            pid = self._id("P")
            sizes = {"buy": self.rng.randint(2, 10) * 100, "sell": self.rng.randint(2, 10) * 100}
            if self.rng.random() < 0.10:  # inventory skew
                sizes[self.rng.choice(("buy", "sell"))] *= self.rng.randint(2, 6)
            book = {
                side: [
                    self.new(self.at(d, t), pid, "QNT", inst, side, sizes[side], bar.bid if side == "buy" else bar.ask)
                ]
                for side in ("buy", "sell")
            }
            if self.rng.random() < 0.15:  # a second level on one side
                side = self.rng.choice(("buy", "sell"))
                price = bar.bid - TICK if side == "buy" else bar.ask + TICK
                book[side].append(
                    self.new(self.at(d, t + 0.05), pid, "QNT", inst, side, self.rng.randint(2, 10) * 100, price)
                )
            life = self.rng.uniform(0.5, 20)
            if self.rng.random() < 0.5:
                side = self.rng.choice(("buy", "sell"))
                first = book[side][0]
                assert first.price is not None
                self.fill(self.at(d, t + life), first, first.quantity, first.price, "passive")
                rest = book["sell" if side == "buy" else "buy"] + book[side][1:]
                for o in rest:
                    self.cancel(self.at(d, t + life + self.rng.uniform(0.2, 3)), o, o.quantity)
            else:
                for o in book["buy"] + book["sell"]:
                    self.cancel(self.at(d, t + life + self.rng.uniform(0, 0.5)), o, o.quantity)

    def self_match(
        self,
        d: date,
        inst: str,
        account: str = "QNT",
        trips: int = 1,
        gap: tuple[float, float] = (0.1, 0.8),
        trader: str | None = None,
    ) -> list[str]:
        """Buy and sell orders of one account matching each other: by accident (one trip) or as wash trades."""
        ids: list[str] = []
        t = self.rng.uniform(1800, SESSION - 3600)
        for _ in range(trips):
            bar = self.bar(inst, d, t)
            price, qty, pid = round(bar.mid, 2), self.rng.randint(10, 30) * 100, self._id("P")
            buy = self.new(self.at(d, t), pid, account, inst, "buy", qty, price, trader=trader)
            sell = self.new(
                self.at(d, t + self.rng.uniform(*gap)), pid, account, inst, "sell", qty, price, trader=trader
            )
            when = self.at(d, t + gap[1] + 0.2)
            ids += [
                buy.id,
                sell.id,
                self.fill(when, buy, qty, price, "passive", account).id,
                self.fill(when, sell, qty, price, "aggressive", account).id,
            ]
            t += self.rng.uniform(300, 1800)
        return ids

    def cross(self, d: date, inst: str, buyer: str, seller: str, dev_bps: float, qty: int) -> list[str]:
        t = self.rng.uniform(3600, SESSION - 3600)
        bar = self.bar(inst, d, t)
        price, pid = round(bar.mid * (1 + dev_bps / 1e4), 2), self._id("P")
        b = self.new(self.at(d, t), pid, buyer, inst, "buy", qty, price, "cross")
        s = self.new(self.at(d, t), pid, seller, inst, "sell", qty, price, "cross")
        when = self.at(d, t + 1)
        return [
            b.id,
            s.id,
            self.fill(when, b, qty, price, "cross", seller).id,
            self.fill(when, s, qty, price, "cross", buyer).id,
        ]

    def moc(self, d: date, inst: str, account: str, side: str, share_of_auction: float) -> list[str]:
        close, volume = self.auctions[(inst, d)]
        qty = max(100, round(volume * share_of_auction / (1 - share_of_auction) / 100) * 100)
        order = self.new(
            self.at(d, SESSION - 600 + self.rng.uniform(0, 300)), self._id("P"), account, inst, side, qty, None, "moc"
        )
        self.auctions[(inst, d)] = (close, volume + qty)
        return [order.id, self.fill(self.at(d, SESSION), order, qty, close, "auction").id]

    def pa_trade(self, emp: Employee, d: date, inst: str, side: str, t: float, usd: float) -> Execution:
        bar = self.bar(inst, d, t)
        price = bar.ask if side == "buy" else bar.bid
        x = Execution(
            self._id("X"),
            self.at(d, t),
            self._id("O"),
            self._id("P"),
            emp.pa_account,
            emp.id,
            emp.desk,
            inst,
            side,
            max(1, round(usd / price)),
            price,
            "broker",
            "broker",
        )
        self.pa.append(x)
        return x

    def normal(self) -> None:
        rng = self.rng
        for d in self.days:
            for inst in self.insts:
                self.algos(d, inst)
                if self.issuer_of[inst] in QUOTED:
                    self.quoting(d, inst)
                    if rng.random() < 0.06:
                        self.self_match(d, inst)
                if rng.random() < 0.03:
                    self.moc(d, inst, "GEF", rng.choice(("buy", "sell")), rng.uniform(0.01, 0.05))
            if rng.random() < 0.7:
                inst = rng.choice(self.insts)
                buyer, seller = rng.choice((("GEF", "CRD"), ("CRD", "GEF"), ("GEF", "QNT"), ("QNT", "GEF")))
                self.cross(d, inst, buyer, seller, rng.uniform(-2, 2), rng.randint(5, 50) * 1000)
        for inst in rng.sample(self.insts, 10):  # index rebalance: heavy, two-way closing-auction flow
            self.moc(REBALANCE_DAY, inst, "QNT", rng.choice(("buy", "sell")), rng.uniform(0.10, 0.35))
        traded = {(x.instrument_id, x.day) for x in self.execs if x.account == "GEF"}
        for emp in EMPLOYEES:
            for _ in range(rng.randint(4, 9)):
                d = rng.choice(self.days)
                names = (
                    [i for i in self.insts if (i, d) in traded]
                    if emp.desk == "us_equity" and rng.random() < 0.5
                    else []
                )
                self.pa_trade(
                    emp,
                    d,
                    rng.choice(names or self.insts),
                    rng.choice(("buy", "sell")),
                    rng.uniform(1800, SESSION - 1800),
                    rng.uniform(10_000, 100_000),
                )

    # ------------------------------------------------------------------ planted cases
    def case(
        self, cid: str, pattern: str, strength: str, account: str, inst: str, d: date, ids: list[str], text: str
    ) -> None:
        self.cases.append(PlantedCase(cid, pattern, strength, account, inst, d, frozenset(ids), text))

    def spoof(
        self,
        cid: str,
        d: date,
        inst: str,
        account: str,
        trader: str,
        layers: int,
        big: int,
        small: int,
        cancel_after: tuple[float, float],
        strength: str,
    ) -> None:
        t = self.rng.uniform(3600, SESSION - 3600)
        bar, pid = self.bar(inst, d, t), self._id("P")
        bids = [
            self.new(
                self.at(d, t + 0.3 * i), pid, account, inst, "buy", big, round(bar.bid - TICK * i, 2), trader=trader
            )
            for i in range(layers)
        ]
        t_sell = t + self.rng.uniform(1, 5)
        sell = self.new(self.at(d, t_sell), pid, account, inst, "sell", small, bar.ask, trader=trader)
        t_fill = t_sell + self.rng.uniform(0.5, 2)
        x = self.fill(self.at(d, t_fill), sell, small, bar.ask, "passive")
        cancels = [self.cancel(self.at(d, t_fill + self.rng.uniform(*cancel_after)), b, b.quantity) for b in bids]
        ids = [e.id for e in (*bids, sell, x, *cancels)]
        self.case(
            cid,
            "spoofing",
            strength,
            account,
            inst,
            d,
            ids,
            f"{layers} bids of {big:,} placed, {small:,} sold, bids cancelled",
        )

    def marking_close(self, cid: str, d: date, inst: str, participation: float, strength: str) -> None:
        bars = self.bars[(inst, d)]
        close, auction = self.auctions[(inst, d)]
        background = sum(b.volume for b in bars[-10:]) + auction
        firm = int(participation / (1 - participation) * background)
        continuous, n, pid = int(firm * 0.7), self.rng.randint(8, 12), self._id("P")
        ids: list[str] = []
        for i in range(n):
            k = MINUTES - 10 + i * 10 // n
            t = k * 60 + self.rng.uniform(0, 50)
            qty = continuous // n if i < n - 1 else continuous - continuous // n * (n - 1)
            order = self.new(self.at(d, t), pid, "GEF", inst, "buy", qty, bars[k].ask, trader="trader-us-2")
            ids += [order.id, self.fill(self.at(d, t + 0.3), order, qty, bars[k].ask, "aggressive").id]
            bars[k] = replace(bars[k], volume=bars[k].volume + qty)
        moc = firm - continuous
        order = self.new(self.at(d, SESSION - 240), pid, "GEF", inst, "buy", moc, None, "moc", trader="trader-us-2")
        ids += [order.id, self.fill(self.at(d, SESSION), order, moc, close, "auction").id]
        self.auctions[(inst, d)] = (close, auction + moc)
        when = "on the quarter-end valuation date" if d.month != (d + timedelta(days=1)).month else "on an ordinary day"
        self.case(
            cid,
            "marking_close",
            strength,
            "GEF",
            inst,
            d,
            ids,
            f"bought {participation:.0%} of the closing volume {when}",
        )

    def front_run(
        self, cid: str, emp: Employee, d: date, inst: str, minutes_ahead: float | None, strength: str
    ) -> None:
        """An employee buys ahead of a block buy by GEF: minutes before it, or (``None``) on the previous trading day."""
        qty = round(self.adv[inst] * self.rng.uniform(0.20, 0.25) / 100) * 100
        pid, _, first = self.parent(
            d, inst, "GEF", "buy", qty, self.rng.uniform(5400, 12600), self.rng.uniform(3600, 5400)
        )
        self.parents.append(("GEF", pid))
        if minutes_ahead is None:
            day = self.days[self.days.index(d) - 1]
            x = self.pa_trade(emp, day, inst, "buy", SESSION - 50 * 60, self.rng.uniform(40_000, 80_000))
        else:
            when = first - timedelta(minutes=minutes_ahead)
            x = self.pa_trade(
                emp, d, inst, "buy", (when - self.at(d, 0)).total_seconds(), self.rng.uniform(40_000, 80_000)
            )
        ahead = (first - x.ts).total_seconds() / 60
        later = self.days[min(self.days.index(d) + 2, len(self.days) - 1)]
        self.pa_trade(emp, later, inst, "sell", self.rng.uniform(3600, 7200), x.notional)
        self.case(
            cid,
            "front_running",
            strength,
            emp.pa_account,
            inst,
            x.day,
            [x.id],
            f"{emp.id} bought {ahead:,.0f} minutes before a block buy by GEF",
        )

    def plant(self) -> None:
        rng, days = self.rng, self.days
        i = self.inst_of
        # spoofing: three clear, two close to the default thresholds
        self.spoof("SP-1", days[2], i["US03"], "GEF", "trader-us-2", 5, 5000, 2000, (0.3, 2), "clear")
        self.spoof("SP-2", date(2026, 9, 22), i["US11"], "GEF", "trader-us-2", 4, 6000, 1500, (0.3, 2), "clear")
        self.spoof("SP-3", days[14], i["US13"], "GEF", "trader-us-2", 4, 5000, 2500, (0.5, 3), "clear")
        self.spoof("SP-4", days[6], i["US06"], "GEF", "trader-us-1", 2, 2500, 1100, (4, 9), "subtle")
        self.spoof("SP-5", days[9], i["US09"], "QNT", "quant-algo-1", 2, 2300, 1000, (3, 8), "subtle")
        # wash trades: repeated round trips in thinly traded names
        thin = sorted(self.insts, key=lambda x: self.adv[x])
        for cid, inst, d, trips, strength in (
            ("WS-1", thin[0], days[4], 5, "clear"),
            ("WS-2", thin[1], days[11], 4, "clear"),
            ("WS-3", thin[2], days[17], 2, "subtle"),
        ):
            ids = self.self_match(d, inst, "GEF", trips, (2, 20), "trader-us-1")
            self.case(cid, "wash", strength, "GEF", inst, d, ids, f"{trips} round trips at the same price")
        # trading ahead of watch-list events: WL-1 (US26, down on 18 Sep) and WL-2 (US31, up on 24 Sep)
        ids: list[str] = []
        for d in (date(2026, 9, 10), date(2026, 9, 11), date(2026, 9, 14)):
            qty = round(self.adv[i["US26"]] * 0.04 / 100) * 100
            _, child_ids, _ = self.parent(
                d, i["US26"], "GEF", "sell", qty, rng.uniform(3600, 9000), 3600, "trader-us-1"
            )
            ids += child_ids
        self.case(
            "TA-1",
            "trading_ahead",
            "clear",
            "GEF",
            i["US26"],
            date(2026, 9, 10),
            ids,
            "GEF sold US26 while the firm was wall-crossed (WL-1)",
        )
        x = self.pa_trade(EMPLOYEES[8], date(2026, 9, 21), i["US31"], "buy", 7200, 60_000)
        self.case(
            "TA-2",
            "trading_ahead",
            "clear",
            x.account,
            i["US31"],
            x.day,
            [x.id],
            "an employee bought US31 during confidential merger talks (WL-2)",
        )
        # unfair internal crosses
        for cid, d, inst, dev, strength in (
            ("CX-1", days[3], i["US12"], 45, "clear"),
            ("CX-2", days[12], i["US15"], 25, "clear"),
            ("CX-3", days[16], i["US18"], 12, "subtle"),
        ):
            self.case(
                cid,
                "crosses",
                strength,
                "GEF",
                inst,
                d,
                self.cross(d, inst, "GEF", "CRD", dev, 40_000),
                f"GEF bought from CRD {dev} bps above the mid",
            )
        # front running: an employee buys ahead of a block buy by GEF; the third one on the previous trading day
        self.front_run("FR-1", EMPLOYEES[1], days[5], i["US05"], 14, "clear")
        self.front_run("FR-2", EMPLOYEES[3], days[13], i["US16"], 38, "clear")
        self.front_run("FR-3", EMPLOYEES[1], days[18], i["US19"], None, "subtle")

    def plan_closes(self) -> None:
        """Marking the close needs its price impact in the market data, so it is planned first."""
        quarter_end, mid_month = date(2026, 9, 30), date(2026, 9, 15)
        before = self.sc.history.book_before(quarter_end)
        held = sorted(self.insts, key=lambda x: -before.qty("GEF", x) * self.sc.prices.close(x, quarter_end))
        self.closing = [
            ("MC-1", quarter_end, held[0], 0.45, 0.0045, "clear"),
            ("MC-2", quarter_end, held[1], 0.38, 0.0035, "clear"),
            ("MC-3", mid_month, held[2], 0.22, 0.0012, "subtle"),
        ]
        for _, d, inst, _, impact, _ in self.closing:
            self.close_plans[(inst, d)] = impact

    def build(self) -> SurveillanceData:
        self.plan_closes()
        self.market()
        self.normal()
        self.plant()
        for cid, d, inst, participation, _, strength in self.closing:
            self.marking_close(cid, d, inst, participation, strength)
        self.orders.sort(key=lambda e: (e.ts, e.id))
        self.execs.sort(key=lambda e: (e.ts, e.id))
        self.pa.sort(key=lambda e: (e.ts, e.id))
        positions = {}
        for d in self.days:
            book = self.sc.history.book_before(d)
            for account in ("GEF", "QNT", "CRD"):
                positions[(account, d)] = {
                    inst: book.qty(account, inst) for inst in self.insts if book.qty(account, inst)
                }
        data = SurveillanceData(
            days=self.days,
            instruments=self.insts,
            orders=self.orders,
            executions=self.execs,
            bars=self.bars,
            auctions=self.auctions,
            pa_trades=self.pa,
            employees={e.id: e for e in EMPLOYEES},
            watch=[e for e in self.sc.lists.entries("watch") if e.issuer_id in UNIVERSE],
            positions=positions,
            cases=sorted(self.cases, key=lambda c: c.id),
            controls={},
            symbols=dict(self.issuer_of),
            issuer_of=dict(self.issuer_of),
        )
        data.controls = {
            (feed, d): data.received(feed, d)
            for feed in ("orders", "executions", "market_data", "pa_trades")
            for d in self.days
        }
        return data


def simulate_month(scenario: Scenario, seed: int = 7) -> SurveillanceData:
    return _Sim(scenario, seed).build()
