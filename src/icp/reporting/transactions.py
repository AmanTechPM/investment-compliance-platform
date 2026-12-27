"""Transaction reports in the style of UK MiFIR, from the firm's fills.

The reporting entity is the firm's UK investment firm, which executes every order in UK- and EU-listed shares. A fill
is reportable when the regulator's instrument reference data lists the instrument on a UK or EU venue on the trading
date. Each report carries a subset of the real fields (who bought and sold, what, how much, at what price, where,
when, whether a sale was short, and who decided and executed it) and the id of the order it came from, so every field
can be traced back to its source.

Two derivations exist side by side. ``expected`` applies the rules correctly to the golden sources. ``as_run`` is the
production pipeline as it actually ran last quarter, with the data and configuration defects listed in ``DEFECTS``.
The factory's controls are judged on whether they find the difference.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from typing import Any

from icp.core.calendars import EU_MARKET, UK_MARKET, US_SEC, Calendar
from icp.core.ids import is_valid_isin
from icp.firm.model import AssetClass, Market, Order, ReferenceData, Side
from icp.reporting.identifiers import (
    BROKERS,
    OFF_VENUE,
    REPORTING_ENTITY,
    VENUES,
    InstrumentReference,
    LeiRegistry,
    is_valid_lei,
)
from icp.scenario import Scenario

CLOSE = {Market.UK: (UK_MARKET, 16, 30), Market.EU: (EU_MARKET, 17, 30)}
SALES = (Side.SELL, Side.SHORT)


@dataclass(frozen=True)
class TxReport:
    trn: str
    action: str  # NEWT (new) or CANC (cancel)
    executing_entity: str
    buyer: str
    seller: str
    capacity: str
    instrument: str
    quantity: int
    price: float
    currency: str
    venue: str
    trading_time: str
    short_selling: str  # SESH, SELL, or "" for a purchase
    decision_maker: str
    executed_by: str
    source: str  # the order id: lineage back to the order management system
    trade_date: date

    FIELDS = ("buyer", "seller", "instrument", "quantity", "price", "currency", "venue", "trading_time",
              "short_selling", "decision_maker", "executed_by")  # fmt: skip

    def as_dict(self) -> dict[str, Any]:
        return {k: getattr(self, k) for k in ("trn", "action", *self.FIELDS, "source")} | {
            "trade_date": self.trade_date.isoformat()
        }


@dataclass(frozen=True)
class Defect:
    id: str
    title: str
    start: date
    end: date
    kind: str  # accuracy, completeness, timeliness

    def active(self, d: date) -> bool:
        return self.start <= d <= self.end


DEFECTS = (
    Defect("D1", "EOF's LEI replaced by the reporting entity's own LEI in the fund master", date(2026, 8, 3), date(2026, 8, 14), "accuracy"),
    Defect("D2", "Short sales mapped to plain sales: the short-selling flag was dropped", date(2026, 9, 1), date(2026, 9, 30), "accuracy"),
    Defect("D3", "The batch for 20 August re-ran with new transaction references", date(2026, 8, 20), date(2026, 8, 20), "completeness"),
    Defect("D4", "UK venue mapped to off-venue (XOFF) after a venue table change", date(2026, 10, 5), date(2026, 10, 16), "accuracy"),
    Defect("D5", "Three EU-listed issuers missing from the scope table since a June data load", date(2026, 7, 1), date(2026, 10, 30), "completeness"),
    Defect("D6", "Execution times written in local time but labelled UTC", date(2026, 7, 20), date(2026, 7, 31), "accuracy"),
    Defect("D7", "The reporting entity's LEI lapsed: renewal missed", date(2026, 9, 14), date(2026, 9, 17), "timeliness"),
    Defect("D8", "Submission dates computed on the US federal calendar instead of the UK one", date(2026, 7, 1), date(2026, 10, 30), "timeliness"),
)  # fmt: skip
SCOPE_GAP_ISSUERS = ("EU02", "EU06", "EU10")


@dataclass
class Sources:
    """The golden sources a report is derived from."""

    scenario: Scenario
    leis: LeiRegistry
    instruments: InstrumentReference
    executing_entity: str = field(init=False)

    def __post_init__(self) -> None:
        self.executing_entity = self.leis.by_name[REPORTING_ENTITY]

    @property
    def ref(self) -> ReferenceData:
        return self.scenario.ref

    def fills(self) -> list[Order]:
        """Fills executed by the reporting entity: every filled order in UK- or EU-listed shares."""
        h = self.scenario.history
        return [o for o in h.orders if h.status[o.id] == "filled" and self.market(o) is not None]

    def market(self, order: Order) -> Market | None:
        inst = self.ref.instruments[order.instrument_id]
        if inst.asset_class is not AssetClass.EQUITY or inst.issuer_id is None:
            return None
        market = self.ref.issuers[inst.issuer_id].market
        return market if market in (Market.UK, Market.EU) else None

    def execution_time(self, order: Order) -> datetime:
        calendar, hour, minute = CLOSE[self.market(order) or Market.UK]
        return calendar.at(order.trade_date, hour, minute)  # the history fills at the closing auction


def _utc(ts: datetime) -> str:
    return ts.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _broker(order: Order) -> str:
    return BROKERS[int(order.id.split("-")[1]) % len(BROKERS)]


def expected(src: Sources, order: Order) -> TxReport | None:
    """The report the rules require for a fill, or None if the fill is not reportable."""
    inst = src.ref.instruments[order.instrument_id]
    if not src.instruments.reportable(inst.id, order.trade_date):
        return None
    fund = src.leis.by_name[src.ref.funds[order.fund_id].legal_entity]
    broker = src.leis.by_name[_broker(order)]
    buying = order.side not in SALES
    return TxReport(
        trn=f"{order.id}-{order.trade_date:%Y%m%d}",
        action="NEWT",
        executing_entity=src.executing_entity,
        buyer=fund if buying else broker,
        seller=broker if buying else fund,
        capacity="AOTC",
        instrument=inst.id,
        quantity=order.quantity,
        price=round(src.scenario.prices.close(inst.id, order.trade_date), 4),
        currency=inst.currency,
        venue=VENUES.get(inst.venue, OFF_VENUE),
        trading_time=_utc(src.execution_time(order)),
        short_selling="" if buying else ("SESH" if order.side is Side.SHORT else "SELL"),
        decision_maker=f"PM-{order.fund_id}",
        executed_by="ALGO-QNT-1" if order.trader.startswith("quant-algo") else order.trader.upper(),
        source=order.id,
        trade_date=order.trade_date,
    )


def _defect(d: date, defect_id: str) -> bool:
    return next(x for x in DEFECTS if x.id == defect_id).active(d)


def as_run(src: Sources, order: Order) -> list[TxReport]:
    """What the production pipeline produced for a fill last quarter, defects included."""
    d = order.trade_date
    inst = src.ref.instruments[order.instrument_id]
    if inst.issuer_id in SCOPE_GAP_ISSUERS and _defect(d, "D5"):
        return []
    report = expected(src, order)
    if report is None:
        return []
    if _defect(d, "D1") and order.fund_id == "EOF":
        side = "buyer" if order.side not in SALES else "seller"
        report = replace(report, **{side: src.executing_entity})
    if _defect(d, "D2") and report.short_selling == "SESH":
        report = replace(report, short_selling="SELL")
    if _defect(d, "D4") and report.venue == "ZUKL":
        report = replace(report, venue=OFF_VENUE)
    if _defect(d, "D6"):
        local = src.execution_time(order).replace(tzinfo=None)
        report = replace(report, trading_time=local.strftime("%Y-%m-%dT%H:%M:%SZ"))
    reports = [report]
    if _defect(d, "D3"):
        reports.append(replace(report, trn=report.trn + "-R1"))
    return reports


# ---------------------------------------------------------------------------------------------- validation
@dataclass(frozen=True)
class Finding:
    rule: str
    trn: str
    message: str


def validate(report: TxReport, submitted_at: datetime | None = None) -> list[Finding]:
    """Checks the firm runs before submitting: formats, and rules that hold within a single report."""
    out = []

    def bad(rule: str, message: str) -> None:
        out.append(Finding(rule, report.trn, message))

    if not is_valid_isin(report.instrument):
        bad("V-ISIN", "instrument is not a valid ISIN")
    for name in ("executing_entity", "buyer", "seller"):
        if not is_valid_lei(getattr(report, name)):
            bad("V-LEI", f"{name} is not a valid LEI")
    if report.capacity == "AOTC" and report.executing_entity in (report.buyer, report.seller):
        bad("V-CAPACITY", "acting as agent (AOTC), the firm cannot be the buyer or the seller")
    if report.quantity <= 0 or report.price <= 0:
        bad("V-AMOUNT", "quantity and price must be positive")
    if report.venue not in (*VENUES.values(), OFF_VENUE):
        bad("V-VENUE", f"unknown venue {report.venue}")
    if report.short_selling not in ("", "SESH", "SSEX", "SELL", "UNDI"):
        bad("V-SHORT", "short-selling indicator invalid")
    try:
        ts = datetime.strptime(report.trading_time, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
        if submitted_at is not None and ts > submitted_at:
            bad("V-TIME", "trading time is after the submission time")
    except ValueError:
        bad("V-TIME", "trading time is not an ISO 8601 UTC timestamp")
    return out


@dataclass
class Gateway:
    """The regulator's side: the firm's own checks plus those only the regulator can run."""

    leis: LeiRegistry
    instruments: InstrumentReference
    accepted: dict[str, TxReport] = field(default_factory=dict)

    def receive(self, reports: Iterable[TxReport], at: datetime) -> list[tuple[TxReport, str | None]]:
        results = []
        for r in reports:
            reason = next((f.rule for f in validate(r, at)), None)
            if reason is None and r.action == "NEWT":
                if self.leis.status_on(r.executing_entity, at.date()) != "ISSUED":  # checked on receipt
                    reason = "G-LEI-EXEC"
                elif not self.instruments.reportable(r.instrument, r.trade_date):
                    reason = "G-INSTRUMENT"
                elif r.trn in self.accepted:
                    reason = "G-DUPLICATE"
            if reason is None:
                if r.action == "CANC":
                    self.accepted.pop(r.trn, None)
                else:
                    self.accepted[r.trn] = r
            results.append((r, reason))
        return results


# ---------------------------------------------------------------------------------------------- deadlines
def deadline(trade_date: date, calendar: Calendar = UK_MARKET) -> datetime:
    """Close of the next working day in the UK."""
    return calendar.at(calendar.add_business_days(trade_date, 1), 23, 59)


def scheduled_submission(trade_date: date, d8: bool) -> datetime:
    """When the production scheduler sent a day's batch: 18:00 London on the next working day of its calendar."""
    calendar = US_SEC if d8 else UK_MARKET
    return UK_MARKET.at(calendar.add_business_days(trade_date, 1), 18, 0)


def next_uk_evening(after: datetime) -> datetime:
    """18:00 London on the first UK working day after ``after``: when a repaired batch can go out."""
    london_day = after.astimezone(UK_MARKET.at(after.date(), 0).tzinfo).date()
    return UK_MARKET.at(UK_MARKET.add_business_days(london_day, 1), 18, 0)
