"""The synthetic firm's reference data, lists, corporate actions and planted storylines.

Issuer names are invented and every domain ends in ``.example``; any resemblance to a real company is coincidental.
The storylines are the scenarios the products must handle (a passive threshold crossing after a buyback, an SEC
deadline that spans Columbus Day, a breach of India's 10% investor-group limit, and so on). Each says what it is
there to demonstrate.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date

from icp.core.ids import synthetic_isin
from icp.firm.model import (
    FX_TO_USD,
    AssetClass,
    CorporateAction,
    Desk,
    Fund,
    Instrument,
    Issuer,
    ListEntry,
    Market,
    ReferenceData,
)

START = date(2026, 7, 1)
END = date(2026, 10, 30)

MARKET_COUNTRIES = {Market.US: ("US",), Market.UK: ("GB",), Market.EU: ("DE", "FR", "NL"), Market.IN: ("IN",)}
MARKET_CURRENCY = {Market.US: "USD", Market.UK: "GBP", Market.EU: "EUR", Market.IN: "INR"}
ISSUER_COUNTS = {Market.US: 60, Market.UK: 12, Market.EU: 16, Market.IN: 12}
SECTORS = (
    "Information Technology",
    "Health Care",
    "Financials",
    "Energy",
    "Consumer Staples",
    "Consumer Discretionary",
    "Industrials",
    "Materials",
    "Utilities",
)
_SUFFIX = {
    "Information Technology": ("Systems", "Software", "Networks", "Microdevices"),
    "Health Care": ("Therapeutics", "Health", "Biosciences", "Diagnostics"),
    "Financials": ("Bancorp", "Financial", "Assurance", "Capital Holdings"),
    "Energy": ("Energy", "Petroleum", "Power", "Renewables"),
    "Consumer Staples": ("Foods", "Provisions", "Household", "Beverages"),
    "Consumer Discretionary": ("Retail", "Brands", "Leisure", "Motors"),
    "Industrials": ("Industries", "Logistics", "Aerospace", "Engineering"),
    "Materials": ("Mining", "Chemicals", "Materials", "Metals"),
    "Utilities": ("Utilities", "Water", "Grid", "Gas"),
}
_PREFIX = (
    "Alderwick",
    "Brightmoor",
    "Cobaltine",
    "Dunharrow",
    "Elmscourt",
    "Fernwold",
    "Glenvarrow",
    "Harrowgate",
    "Ironmere",
    "Juniperline",
    "Kestrelby",
    "Larchwood",
    "Marlowe Vale",
    "Northcairn",
    "Oakhollow",
    "Pinewick",
    "Quarrington",
    "Redmarsh",
    "Silverlode",
    "Thornwick",
    "Uplandia",
    "Valecrest",
    "Westerhay",
    "Yarrowmere",
    "Ashcombe",
    "Beaconfield",
    "Caldermoor",
    "Driftmere",
    "Eastwold",
    "Foxhaven",
    "Greywater",
    "Hollinsby",
    "Ivymere",
    "Kingsholt",
    "Lowfell",
    "Millstrand",
    "Newbarrow",
    "Orchardine",
    "Pembrook",
    "Rosethorne",
)

# Issuers the storylines and planted orders depend on: market, country, sector, price, shares outstanding.
STORY_ISSUERS: dict[str, tuple[Market, str, str, float, int]] = {
    "US05": (Market.US, "US", "Industrials", 42.0, 75_000_000),
    "US08": (Market.US, "US", "Financials", 88.0, 600_000_000),
    "US11": (Market.US, "US", "Health Care", 23.5, 120_000_000),
    "US17": (Market.US, "US", "Information Technology", 61.0, 40_000_000),
    "US23": (Market.US, "US", "Consumer Staples", 35.0, 90_000_000),
    "US29": (Market.US, "US", "Materials", 18.0, 150_000_000),
    "US33": (Market.US, "US", "Energy", 27.0, 110_000_000),
    "US36": (Market.US, "US", "Utilities", 54.0, 60_000_000),
    "EU03": (Market.EU, "DE", "Industrials", 31.0, 200_000_000),
    "EU07": (Market.EU, "FR", "Consumer Discretionary", 64.0, 150_000_000),
    "UK02": (Market.UK, "GB", "Consumer Staples", 4.20, 900_000_000),
    "UK05": (Market.UK, "GB", "Energy", 6.80, 1_200_000_000),
    "IN04": (Market.IN, "IN", "Materials", 820.0, 220_000_000),
    "IN07": (Market.IN, "IN", "Financials", 560.0, 180_000_000),
}
# Issuers reserved for planted pre-trade orders: no background trading touches them.
PLANTED_ISSUERS = ("US03", "US12", "US13", "US15", "US20", "EU05", "US01")
ADR_ISSUERS = {"UK02": 4, "UK05": 4, "EU03": 1, "EU07": 1, "IN04": 2, "UK01": 4, "EU01": 1, "IN01": 2}
OPTION_ISSUERS = ("US01", "US02", "US04", "US06", "US07", "US08", "US09", "US10")
CONVERTIBLE_ISSUERS = ("US01", "US02", "US08", "US12", "US13", "US14")
CDS_ISSUERS = ("US01", "US02", "US03", "US08", "US12", "US13", "US14", "US15")
COMMODITY = "SWH"
FUTURES = (
    ("SWH-U26", date(2026, 9, 1), date(2026, 9, 14)),
    ("SWH-Z26", date(2026, 12, 1), date(2026, 12, 14)),
    ("SWH-H27", date(2027, 3, 1), date(2027, 3, 12)),
)
FUTURES_MULTIPLIER = 5_000  # units of the synthetic commodity per contract


@dataclass(frozen=True)
class IssuerSeed:
    price: float
    shares: int


@dataclass(frozen=True)
class Storyline:
    """A planted position path. Waypoints are percentages of the issuer's shares outstanding at the start
    (or contract counts for futures), linearly interpolated over trading days."""

    id: str
    instrument_id: str
    kind: str  # "long", "short" or "futures"
    funds: tuple[tuple[str, float], ...]
    waypoints: tuple[tuple[date, float], ...]
    demonstrates: str


def _issuers(rng: random.Random) -> tuple[dict[str, Issuer], dict[str, IssuerSeed]]:
    prefixes = list(_PREFIX)
    rng.shuffle(prefixes)
    issuers: dict[str, Issuer] = {}
    seeds: dict[str, IssuerSeed] = {}
    k = 0
    for market, count in ISSUER_COUNTS.items():
        countries = MARKET_COUNTRIES[market]
        for n in range(1, count + 1):
            iid = f"{market.value}{n:02d}"
            if iid in STORY_ISSUERS:
                _, country, sector, price, shares = STORY_ISSUERS[iid]
            else:
                country = countries[n % len(countries)]
                sector = SECTORS[(n + k) % len(SECTORS)]
                price = {
                    Market.US: rng.uniform(15, 250),
                    Market.UK: rng.uniform(2, 30),
                    Market.EU: rng.uniform(12, 180),
                    Market.IN: rng.uniform(250, 3000),
                }[market]
                cap_usd = 10 ** rng.uniform(10.2, 11.2)  # roughly $16bn to $160bn: background positions stay small
                shares = int(cap_usd / (price * FX_TO_USD[MARKET_CURRENCY[market]]) // 1000 * 1000)
            prefix = prefixes[k % len(prefixes)]
            suffix = _SUFFIX[sector][k // len(prefixes) % len(_SUFFIX[sector])]
            slug = prefix.lower().replace(" ", "")
            issuers[iid] = Issuer(
                id=iid,
                name=f"{prefix} {suffix}",
                country=country,
                market=market,
                sector=sector,
                currency=MARKET_CURRENCY[market],
                domain=f"{slug}-{suffix.split()[0].lower()}.example",
            )
            seeds[iid] = IssuerSeed(price=round(price, 2), shares=shares)
            k += 1
    return issuers, seeds


def _instruments(issuers: dict[str, Issuer], seeds: dict[str, IssuerSeed]) -> dict[str, Instrument]:
    out: dict[str, Instrument] = {}
    counter = 0

    def isin() -> str:
        nonlocal counter
        counter += 1
        return synthetic_isin(counter)

    for iid, issuer in issuers.items():
        venue = f"{issuer.market.value}-LIT-1"
        equity = Instrument(
            isin(), iid, f"{issuer.name} ordinary shares", AssetClass.EQUITY, issuer.currency, iid, venue=venue
        )
        out[equity.id] = equity
        if iid in ADR_ISSUERS:
            ratio = ADR_ISSUERS[iid]
            adr = Instrument(
                isin(),
                f"{iid}.ADR",
                f"{issuer.name} ADR ({ratio}:1)",
                AssetClass.ADR,
                "USD",
                iid,
                underlying_id=equity.id,
                shares_per_unit=ratio,
                venue="US-LIT-1",
            )
            out[adr.id] = adr
        if iid in OPTION_ISSUERS:
            strike = round(seeds[iid].price * 1.05)
            for kind, delta in (("call", 0.5), ("put", -0.5)):
                opt = Instrument(
                    isin(),
                    f"{iid} {kind[0].upper()}{strike} DEC26",
                    f"{issuer.name} Dec-26 {kind}",
                    AssetClass.OPTION,
                    "USD",
                    iid,
                    underlying_id=equity.id,
                    shares_per_unit=100,
                    delta=delta,
                    multiplier=100,
                    option_type=kind,
                    exercisable_60d=kind == "call",
                    expiry=date(2026, 12, 18),
                    venue="US-OPT-1",
                )
                out[opt.id] = opt
        if iid in CONVERTIBLE_ISSUERS:
            ratio = max(1, round(1000 / (1.3 * seeds[iid].price)))
            conv = Instrument(
                isin(),
                f"{iid} CV 2029",
                f"{issuer.name} 2.5% convertible 2029",
                AssetClass.CONVERTIBLE,
                "USD",
                iid,
                underlying_id=equity.id,
                shares_per_unit=ratio,
                delta=0.6,
                exercisable_60d=True,
                venue="US-OTC",
            )
            out[conv.id] = conv
        if iid in CDS_ISSUERS:
            cds = Instrument(
                isin(),
                f"{iid} CDS 5Y",
                f"{issuer.name} 5-year CDS (notional)",
                AssetClass.CDS,
                "USD",
                iid,
                shares_per_unit=0,
                delta=0.0,
                venue="US-OTC",
            )
            out[cds.id] = cds
    for code, month, expiry in FUTURES:
        fut = Instrument(
            code,
            code,
            f"Synthetic wheat future {month:%b-%y}",
            AssetClass.FUTURE,
            "USD",
            None,
            shares_per_unit=0,
            delta=0.0,
            multiplier=FUTURES_MULTIPLIER,
            commodity=COMMODITY,
            contract_month=month,
            expiry=expiry,
            venue="FUT-1",
        )
        out[fut.id] = fut
    return out


DESKS = (
    Desk("us_equity", "US equities", ("US",), ("trader-us-1", "trader-us-2")),
    Desk("eu_equity", "European equities", ("UK", "EU"), ("trader-eu-1", "trader-eu-2")),
    Desk("india_equity", "India equities", ("IN",), ("trader-in-1",)),
    Desk("credit", "Credit", ("US",), ("trader-cr-1",)),
    Desk("macro", "Global macro", ("FUT",), ("trader-mac-1",)),
    Desk("quant", "Systematic", ("US",), ("quant-algo-1",)),
)
FUNDS = (
    Fund(
        "GEF", "Example Global Equity Fund LP", "Example Global Equity Fund LP", "US", 6.0e9, ("us_equity", "eu_equity")
    ),
    Fund(
        "EOF",
        "Example European Opportunities Fund",
        "Example European Opportunities ICAV",
        "IE",
        1.5e9,
        ("eu_equity",),
        frozenset({"ucits"}),
    ),
    Fund("QNT", "Example Systematic Fund LP", "Example Systematic Fund LP", "US", 3.0e9, ("quant",)),
    Fund(
        "CRD", "Example Credit Opportunities Fund LP", "Example Credit Opportunities Fund LP", "US", 2.0e9, ("credit",)
    ),
    Fund("MAC", "Example Global Macro Fund Ltd", "Example Global Macro Fund Ltd", "KY", 4.0e9, ("macro",)),
    Fund(
        "MCT",
        "Example Macro Managed Account",
        "Example Macro Managed Account LLC",
        "US",
        0.3e9,
        ("macro",),
        frozenset({"iac_exempt"}),
    ),
    Fund(
        "IN1",
        "Example India Fund I",
        "Example India Fund I",
        "MU",
        2.0e9,
        ("india_equity",),
        frozenset({"fpi"}),
        "IG-1",
    ),
    Fund(
        "IN2",
        "Example India Fund II",
        "Example India Fund II",
        "MU",
        1.5e9,
        ("india_equity",),
        frozenset({"fpi"}),
        "IG-1",
    ),
)


def build_reference(seed: int) -> tuple[ReferenceData, dict[str, IssuerSeed]]:
    rng = random.Random(seed)
    issuers, seeds = _issuers(rng)
    instruments = _instruments(issuers, seeds)
    ref = ReferenceData(
        issuers=issuers,
        instruments=instruments,
        funds={f.id: f for f in FUNDS},
        desks={d.id: d for d in DESKS},
    )
    return ref, seeds


CORPORATE_ACTIONS = (
    ("CA-1", "US29", "buyback", date(2026, 9, 1), date(2026, 9, 15), 0.94),
    ("CA-2", "EU03", "issuance", date(2026, 8, 14), date(2026, 8, 24), 1.08),
    ("CA-3", "US14", "issuance", date(2026, 7, 10), date(2026, 7, 20), 1.02),
    ("CA-4", "UK09", "buyback", date(2026, 8, 20), date(2026, 9, 1), 0.97),
)


def corporate_actions(seeds: dict[str, IssuerSeed]) -> list[CorporateAction]:
    out = []
    for ca_id, iid, kind, announced, effective, factor in CORPORATE_ACTIONS:
        before = seeds[iid].shares
        out.append(CorporateAction(ca_id, iid, kind, announced, effective, before, int(before * factor)))
    return out


def list_entries() -> list[ListEntry]:
    return [
        ListEntry("RL-1", "restricted", "UK05", date(2026, 8, 3), None, "Firm advising on a transaction (synthetic)"),
        ListEntry("RL-2", "restricted", "US08", date(2026, 8, 3), None, "Affiliate holds a board seat (synthetic)"),
        ListEntry("RL-3", "restricted", "US20", date(2026, 7, 6), date(2026, 8, 28), "Lock-up after a placement"),
        ListEntry(
            "GL-1",
            "grey",
            "EU07",
            date(2026, 8, 17),
            date(2026, 9, 4),
            "Early approach about a possible offer",
            event_date=date(2026, 9, 4),
            event_direction=1,
        ),
        ListEntry(
            "WL-1",
            "watch",
            "US26",
            date(2026, 9, 8),
            date(2026, 9, 18),
            "Wall-crossed for a placement",
            event_date=date(2026, 9, 18),
            event_direction=-1,
        ),
        ListEntry(
            "WL-2",
            "watch",
            "US31",
            date(2026, 9, 14),
            date(2026, 9, 24),
            "Confidential merger discussions",
            event_date=date(2026, 9, 24),
            event_direction=1,
        ),
        ListEntry(
            "WL-3",
            "watch",
            "UK08",
            date(2026, 9, 3),
            date(2026, 9, 15),
            "Advising the issuer on a disposal",
            event_date=date(2026, 9, 15),
            event_direction=1,
        ),
        ListEntry(
            "WL-4",
            "watch",
            "EU11",
            date(2026, 9, 9),
            date(2026, 9, 22),
            "Private-side credit discussions",
            event_date=date(2026, 9, 22),
            event_direction=-1,
        ),
    ]


def _w(*points: tuple[int, int, float]) -> tuple[tuple[date, float], ...]:
    return tuple((date(2026, m, d), v) for m, d, v in points)


def storylines(ref: ReferenceData) -> list[Storyline]:
    eq = {iid: ref.equity_of(iid).id for iid in STORY_ISSUERS}
    return [
        Storyline(
            "S1",
            eq["US05"],
            "long",
            (("GEF", 0.7), ("QNT", 0.3)),
            _w((7, 1, 4.40), (8, 14, 5.40), (10, 30, 5.40)),
            "Crosses 5% mid-quarter and is still above it at quarter-end: initial 13G due 45 days later",
        ),
        Storyline(
            "S2",
            eq["US11"],
            "long",
            (("GEF", 1.0),),
            _w((7, 1, 4.50), (7, 24, 5.20), (9, 10, 4.70), (10, 30, 4.70)),
            "Above 5% only inside the quarter: a qualified institutional investor owes no 13G",
        ),
        Storyline(
            "S3",
            eq["US17"],
            "long",
            (("GEF", 0.6), ("QNT", 0.4)),
            _w((7, 1, 8.80), (8, 20, 10.30), (10, 30, 10.30)),
            "13G on file; above 10% at a month-end: amendment within 5 business days, across Labor Day",
        ),
        Storyline(
            "S4",
            eq["US23"],
            "long",
            (("GEF", 1.0),),
            _w((7, 1, 3.00), (10, 2, 4.95), (10, 5, 5.30), (10, 30, 6.60)),
            "Control intent: 13D within 5 SEC business days, across Columbus Day, then a 1% amendment",
        ),
        Storyline(
            "S5",
            eq["US29"],
            "long",
            (("GEF", 1.0),),
            _w((7, 1, 4.85), (10, 30, 4.85)),
            "No trading: a buyback lifts the holding above 5% (a passive crossing); one vendor misses it",
        ),
        Storyline(
            "S6",
            eq["US33"],
            "long",
            (("QNT", 1.0),),
            _w((7, 1, 4.60), (9, 20, 5.20), (10, 30, 5.20)),
            "Above 5% at quarter-end while one vendor's shares outstanding is wrong by a factor of ten",
        ),
        Storyline(
            "S7",
            eq["US36"],
            "long",
            (("GEF", 0.6), ("QNT", 0.4)),
            _w((7, 1, 14.40), (10, 30, 14.40)),
            "Close to the firm's 14.9% ownership limit, where the two vendors' shares outstanding differ",
        ),
        Storyline(
            "S8",
            eq["EU03"],
            "short",
            (("GEF", 0.6), ("QNT", 0.4)),
            _w((7, 1, 0.05), (7, 20, 0.13), (8, 10, 0.27), (9, 1, 0.52), (9, 21, 0.45), (10, 30, 0.45)),
            "EU net short notifications at each 0.1% step, public at 0.5%; a share issuance moves it passively",
        ),
        Storyline(
            "S9",
            eq["UK02"],
            "short",
            (("GEF", 1.0),),
            _w((7, 1, 0.15), (7, 8, 0.24), (7, 20, 0.55), (10, 30, 0.55)),
            "UK net short positions before and after the regime change on 13 July 2026",
        ),
        Storyline(
            "S10",
            eq["IN04"],
            "long",
            (("IN1", 0.6), ("IN2", 0.4)),
            _w((7, 1, 4.60), (7, 22, 5.20), (8, 26, 7.40), (10, 30, 7.40)),
            "India takeover-code disclosures: reaching 5%, then a change of more than 2%",
        ),
        Storyline(
            "S11",
            eq["IN07"],
            "long",
            (("IN1", 0.5), ("IN2", 0.5)),
            _w((7, 1, 9.20), (8, 5, 9.85), (8, 12, 10.15), (8, 17, 9.80), (10, 30, 9.80)),
            "The investor group breaches India's 10% foreign portfolio limit; the legacy engine had no check",
        ),
        Storyline(
            "S12",
            "SWH-U26",
            "futures",
            (("MAC", 1.0),),
            _w((7, 1, 250), (8, 28, 420), (9, 9, 640), (9, 11, 0)),
            "Spot-month position limit breached by the aggregated accounts",
        ),
        Storyline(
            "S13",
            "SWH-U26",
            "futures",
            (("MCT", 1.0),),
            _w((7, 1, 100), (9, 11, 0)),
            "Account run by an independent controller: left out of aggregation except in the spot month",
        ),
        Storyline(
            "S14",
            "SWH-Z26",
            "futures",
            (("MAC", 1.0),),
            _w((7, 1, 0), (9, 8, 0), (9, 11, 640), (10, 30, 900)),
            "Rolling into the next contract month",
        ),
    ]
