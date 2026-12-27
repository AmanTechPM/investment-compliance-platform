"""Surveillance data: order events, executions, minute bars, closing auctions and personal-account trades.

Every record carries an event id. Planted cases list the ids of the events that make them up, so the harness can tell
which alerts found which cases. The source systems also send control totals (how many records they sent each day),
which the completeness check compares with what arrived.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from typing import Any

from icp.firm.model import ListEntry

FEEDS = ("orders", "executions", "market_data", "pa_trades")


@dataclass(frozen=True)
class OrderEvent:
    id: str
    ts: datetime
    kind: str  # new | cancel
    order_id: str
    parent_id: str
    account: str
    trader: str
    desk: str
    instrument_id: str
    side: str  # buy | sell
    quantity: int
    price: float | None
    order_type: str = "limit"  # limit | moc

    @property
    def day(self) -> date:
        return self.ts.date()


@dataclass(frozen=True)
class Execution:
    id: str
    ts: datetime
    order_id: str
    parent_id: str
    account: str
    trader: str
    desk: str
    instrument_id: str
    side: str
    quantity: int
    price: float
    liquidity: str  # passive | aggressive | auction | cross | broker
    counterparty: str = "market"

    @property
    def day(self) -> date:
        return self.ts.date()

    @property
    def notional(self) -> float:
        return self.quantity * self.price


@dataclass(frozen=True)
class Bar:
    instrument_id: str
    ts: datetime  # start of the minute
    bid: float
    ask: float
    last: float
    volume: int

    @property
    def mid(self) -> float:
        return (self.bid + self.ask) / 2


@dataclass(frozen=True)
class Employee:
    id: str
    desk: str
    role: str
    pa_account: str


@dataclass(frozen=True)
class PlantedCase:
    id: str
    pattern: str
    strength: str  # clear | subtle
    account: str
    instrument_id: str
    day: date
    event_ids: frozenset[str]
    description: str


@dataclass
class SurveillanceData:
    days: list[date]
    instruments: list[str]
    orders: list[OrderEvent]
    executions: list[Execution]
    bars: dict[tuple[str, date], list[Bar]]
    auctions: dict[tuple[str, date], tuple[float, int]]  # closing price and auction volume
    pa_trades: list[Execution]
    employees: dict[str, Employee]
    watch: list[ListEntry]
    positions: dict[tuple[str, date], dict[str, int]]  # start-of-day positions per account and day
    cases: list[PlantedCase]
    controls: dict[tuple[str, date], int]  # records the source says it sent, per feed and day
    symbols: dict[str, str] = field(default_factory=dict)
    issuer_of: dict[str, str] = field(default_factory=dict)
    _index: dict[str, Any] = field(default_factory=dict, repr=False)

    # ------------------------------------------------------------------ lookups
    def orders_by_group(self) -> dict[tuple[str, str, date], list[OrderEvent]]:
        if "orders" not in self._index:
            groups: dict[tuple[str, str, date], list[OrderEvent]] = defaultdict(list)
            for e in self.orders:
                groups[(e.account, e.instrument_id, e.day)].append(e)
            self._index["orders"] = dict(groups)
        return self._index["orders"]

    def executions_by_group(self) -> dict[tuple[str, str, date], list[Execution]]:
        if "executions" not in self._index:
            groups: dict[tuple[str, str, date], list[Execution]] = defaultdict(list)
            for e in self.executions:
                groups[(e.account, e.instrument_id, e.day)].append(e)
            self._index["executions"] = dict(groups)
        return self._index["executions"]

    def bar_at(self, instrument_id: str, ts: datetime) -> Bar | None:
        """The minute bar containing ``ts``, or None if market data for that minute is missing."""
        if "bars" not in self._index:
            self._index["bars"] = {(b.instrument_id, b.ts): b for bars in self.bars.values() for b in bars}
        return self._index["bars"].get((instrument_id, ts.replace(second=0, microsecond=0)))

    def received(self, feed: str, d: date) -> int:
        if feed == "orders":
            return sum(1 for e in self.orders if e.day == d)
        if feed == "executions":
            return sum(1 for e in self.executions if e.day == d)
        if feed == "market_data":
            return sum(len(v) for (_, day), v in self.bars.items() if day == d)
        if feed == "pa_trades":
            return sum(1 for e in self.pa_trades if e.day == d)
        raise KeyError(feed)

    # ------------------------------------------------------------------ degraded copies, for experiments
    def without(self, **drop: Any) -> SurveillanceData:
        """A copy with records removed, as an outage would remove them. The control totals stay as the sources sent
        them. ``drop`` maps a feed to a predicate that is true for each record lost."""
        out = replace(self, _index={})
        if "orders" in drop:
            out.orders = [e for e in self.orders if not drop["orders"](e)]
        if "executions" in drop:
            out.executions = [e for e in self.executions if not drop["executions"](e)]
        if "pa_trades" in drop:
            out.pa_trades = [e for e in self.pa_trades if not drop["pa_trades"](e)]
        if "market_data" in drop:
            out.bars = {k: [b for b in v if not drop["market_data"](b)] for k, v in self.bars.items()}
        return out
