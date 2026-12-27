"""The data model shared by every product: issuers, instruments, funds, orders and list entries."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum


class Market(StrEnum):
    US = "US"
    UK = "UK"
    EU = "EU"
    IN = "IN"


class AssetClass(StrEnum):
    EQUITY = "equity"
    ADR = "adr"
    CONVERTIBLE = "convertible"
    OPTION = "option"
    CDS = "cds"
    FUTURE = "future"


class Side(StrEnum):
    BUY = "buy"
    SELL = "sell"
    SHORT = "short"
    COVER = "cover"


SIDE_SIGN = {Side.BUY: 1, Side.COVER: 1, Side.SELL: -1, Side.SHORT: -1}

# Constant synthetic FX rates to USD (a real platform would use the day's fixing).
FX_TO_USD = {"USD": 1.0, "GBP": 1.27, "EUR": 1.09, "INR": 0.012}


@dataclass(frozen=True)
class Issuer:
    id: str
    name: str
    country: str
    market: Market
    sector: str
    currency: str
    domain: str


@dataclass(frozen=True)
class Instrument:
    """A tradable instrument. ``shares_per_unit`` converts one unit into underlying shares.

    ADRs carry their ratio, convertibles their conversion ratio, options their multiplier. ``delta`` is a synthetic
    constant used for delta-adjusted (net short) positions; ``exercisable_60d`` marks rights to acquire shares within
    60 days, which count towards beneficial ownership.
    """

    id: str
    symbol: str
    name: str
    asset_class: AssetClass
    currency: str
    issuer_id: str | None
    underlying_id: str | None = None
    shares_per_unit: int = 1
    delta: float = 1.0
    multiplier: int = 1
    option_type: str | None = None
    exercisable_60d: bool = False
    commodity: str | None = None
    contract_month: date | None = None
    expiry: date | None = None
    venue: str = ""


@dataclass(frozen=True)
class Fund:
    id: str
    name: str
    legal_entity: str
    domicile: str
    nav_usd: float
    desks: tuple[str, ...]
    flags: frozenset[str] = frozenset()  # "ucits", "fpi", "iac_exempt"
    investor_group: str | None = None


@dataclass(frozen=True)
class Desk:
    id: str
    name: str
    markets: tuple[str, ...]
    traders: tuple[str, ...]


@dataclass(frozen=True)
class CorporateAction:
    id: str
    issuer_id: str
    kind: str  # "buyback" or "issuance"
    announced: date
    effective: date
    shares_before: int
    shares_after: int


@dataclass(frozen=True)
class ListEntry:
    """An entry on the restricted, watch or grey list. ``funds`` empty means firm-wide."""

    id: str
    list_name: str
    issuer_id: str
    added: date
    removed: date | None
    reason: str
    funds: tuple[str, ...] = ()
    event_date: date | None = None  # watch/grey: when the information became public
    event_direction: int = 0  # +1 if the announcement moved the price up, -1 if down

    def active_on(self, d: date) -> bool:
        return self.added <= d and (self.removed is None or d < self.removed)


@dataclass(frozen=True)
class Locate:
    id: str
    fund_id: str
    instrument_id: str
    trade_date: date
    quantity: int
    lender: str


@dataclass(frozen=True)
class Order:
    id: str
    ts: datetime
    trade_date: date
    fund_id: str
    desk_id: str
    trader: str
    instrument_id: str
    side: Side
    quantity: int
    limit_price: float | None = None
    tag: str = ""  # which synthetic scenario produced the order (for analysis only; engines never read it)

    @property
    def signed_quantity(self) -> int:
        return SIDE_SIGN[self.side] * self.quantity


@dataclass
class ReferenceData:
    issuers: dict[str, Issuer]
    instruments: dict[str, Instrument]
    funds: dict[str, Fund]
    desks: dict[str, Desk]
    management_entity: str = "Example Capital Management LP"
    _by_issuer: dict[str, list[Instrument]] = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        for inst in self.instruments.values():
            if inst.issuer_id is not None:
                self._by_issuer.setdefault(inst.issuer_id, []).append(inst)

    def instruments_of(self, issuer_id: str) -> list[Instrument]:
        return self._by_issuer.get(issuer_id, [])

    def issuer_of(self, instrument_id: str) -> Issuer | None:
        issuer_id = self.instruments[instrument_id].issuer_id
        return None if issuer_id is None else self.issuers[issuer_id]

    def equity_of(self, issuer_id: str) -> Instrument:
        return next(i for i in self.instruments_of(issuer_id) if i.asset_class is AssetClass.EQUITY)

    def investor_groups(self) -> dict[str, list[str]]:
        groups: dict[str, list[str]] = {}
        for fund in self.funds.values():
            if fund.investor_group:
                groups.setdefault(fund.investor_group, []).append(fund.id)
        return groups
