"""Identifiers and registries that reports depend on, all synthetic.

* LEIs follow ISO 17442: 20 characters ending in two check digits computed with ISO 7064 MOD 97-10. Every LEI here uses
  the synthetic prefix ``ZZZZ`` and carries a registration history, so a report can be checked against the LEI's
  status on the trading date, as a regulator does.
* Venue codes stand in for ISO 10383 market identifier codes; ``XOFF`` (off venue) is the standard code.
* The regulator's instrument reference data says which instruments are reportable, and from when.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from icp.firm.model import AssetClass, Market, ReferenceData


def _numeric(text: str) -> str:
    return "".join(str(int(c, 36)) for c in text.upper())


def lei_check_digits(base18: str) -> str:
    return f"{98 - int(_numeric(base18) + '00') % 97:02d}"


def make_lei(code: str) -> str:
    base = ("ZZZZ00" + code.upper().ljust(12, "0"))[:18]
    return base + lei_check_digits(base)


def is_valid_lei(lei: str) -> bool:
    return len(lei) == 20 and lei.isalnum() and lei == lei.upper() and int(_numeric(lei)) % 97 == 1


@dataclass(frozen=True)
class LeiRecord:
    lei: str
    name: str
    status_periods: tuple[tuple[date, date | None, str], ...]  # (from, to inclusive, status)
    next_renewal: date

    def status_on(self, d: date) -> str:
        for start, end, status in self.status_periods:
            if start <= d and (end is None or d <= end):
                return status
        return "UNKNOWN"


REPORTING_ENTITY = "Example Capital (UK) LLP"
BROKERS = ("Broker A (synthetic)", "Broker B (synthetic)", "Broker C (synthetic)")
LAPSE = (date(2026, 9, 14), date(2026, 9, 17))  # the reporting entity's LEI lapsed: renewal was missed


@dataclass
class LeiRegistry:
    records: dict[str, LeiRecord] = field(default_factory=dict)
    by_name: dict[str, str] = field(default_factory=dict)

    def add(self, name: str, code: str, periods: tuple[tuple[date, date | None, str], ...], next_renewal: date) -> str:
        lei = make_lei(code)
        self.records[lei] = LeiRecord(lei, name, periods, next_renewal)
        self.by_name[name] = lei
        return lei

    def status_on(self, lei: str, d: date) -> str:
        record = self.records.get(lei)
        return record.status_on(d) if record else "UNKNOWN"

    def expiring(self, d: date, within_days: int = 30) -> list[LeiRecord]:
        """LEIs whose renewal falls due within ``within_days`` of ``d``: the preventive check."""
        return [r for r in self.records.values() if d <= r.next_renewal <= d + timedelta(days=within_days)]


def lei_registry(ref: ReferenceData) -> LeiRegistry:
    registry = LeiRegistry()
    always = ((date(2015, 1, 1), None, "ISSUED"),)
    lapsed = ((date(2015, 1, 1), LAPSE[0] - timedelta(days=1), "ISSUED"), (LAPSE[0], LAPSE[1], "LAPSED"),
              (LAPSE[1] + timedelta(days=1), None, "ISSUED"))  # fmt: skip
    registry.add(REPORTING_ENTITY, "EXCAPUKLLP", lapsed, next_renewal=LAPSE[0])
    for fund in ref.funds.values():
        registry.add(fund.legal_entity, f"FUND{fund.id}", always, next_renewal=date(2027, 3, 31))
    for i, broker in enumerate(BROKERS):
        registry.add(broker, f"BROKER{i + 1}", always, next_renewal=date(2027, 6, 30))
    return registry


VENUES = {"UK-LIT-1": "ZUKL", "EU-LIT-1": "ZEUL", "US-LIT-1": "ZUSL", "US-OPT-1": "ZUSO"}
OFF_VENUE = "XOFF"


@dataclass(frozen=True)
class InstrumentReference:
    """The regulator's view of reportable instruments: those admitted to trading or traded on a UK or EU venue."""

    venues: dict[str, frozenset[str]]  # instrument id -> {"UK", "EU"}
    listed_from: date = date(2000, 1, 1)

    def reportable(self, instrument_id: str, d: date) -> bool:
        return bool(self.venues.get(instrument_id)) and d >= self.listed_from


def instrument_reference(ref: ReferenceData) -> InstrumentReference:
    venues: dict[str, frozenset[str]] = {}
    for inst in ref.instruments.values():
        if inst.asset_class is not AssetClass.EQUITY or inst.issuer_id is None:
            continue
        market = ref.issuers[inst.issuer_id].market
        if market is Market.UK:
            venues[inst.id] = frozenset({"UK"})
        elif market is Market.EU:  # every other EU issuer also trades on a UK multilateral trading facility
            venues[inst.id] = frozenset({"EU", "UK"}) if int(inst.issuer_id[2:]) % 2 == 0 else frozenset({"EU"})
    return InstrumentReference(venues)
