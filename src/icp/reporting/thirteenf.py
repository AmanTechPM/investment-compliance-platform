"""Form 13F holdings reports, simplified: the US adviser's quarter-end long positions in 13(f) securities.

13(f) securities here are US exchange-listed shares and ADRs. Listed options and some convertibles are also on the
SEC's official list; they are left out to keep the model small. Long positions are aggregated across every fund the
adviser manages (short positions are not reported and are never netted against longs), valued at the quarter-end
close and rounded to the nearest dollar. Holdings of fewer than 10,000 shares and less than $200,000 in value may be
omitted. A manager files if its 13(f) securities reached $100 million at any month-end of the year; the report is due
45 days after the quarter-end.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import Any

from icp.core.calendars import US_SEC, month_end
from icp.core.ids import is_valid_isin
from icp.firm.model import AssetClass
from icp.reporting.transactions import Defect
from icp.scenario import Scenario

QUARTER_END = date(2026, 9, 30)
THRESHOLD_USD = 100_000_000
DE_MINIMIS = (10_000, 200_000)
DEFECTS_13F = (
    Defect(
        "F1", "Two US issuers missing the 13(f) flag in the security master", QUARTER_END, QUARTER_END, "completeness"
    ),
    Defect(
        "F2",
        "ADR values loaded in thousands of dollars, the convention before 2023",
        QUARTER_END,
        QUARTER_END,
        "accuracy",
    ),
    Defect(
        "F3",
        "Short positions in one fund netted against long positions in another",
        QUARTER_END,
        QUARTER_END,
        "accuracy",
    ),
)


@dataclass(frozen=True)
class Line:
    issuer: str
    title_of_class: str
    identifier: str  # the ISIN stands in for the CUSIP
    value_usd: int
    shares: int
    sh_prn: str = "SH"
    discretion: str = "SOLE"

    @property
    def key(self) -> str:
        return self.identifier


def is_13f_security(scenario: Scenario, instrument_id: str) -> bool:
    inst = scenario.ref.instruments[instrument_id]
    return inst.venue == "US-LIT-1" and inst.asset_class in (AssetClass.EQUITY, AssetClass.ADR)


def _positions(scenario: Scenario, d: date) -> dict[str, list[int]]:
    held: dict[str, list[int]] = defaultdict(list)
    for (_, inst_id), qty in scenario.history.positions_on(d).items():
        if qty and is_13f_security(scenario, inst_id):
            held[inst_id].append(qty)
    return held


def reported_value(shares: int, price: float) -> int:
    """Form 13F values are in whole dollars, rounded to the nearest dollar, for filings made from 3 January 2023."""
    return round(shares * price)


def _line(scenario: Scenario, inst_id: str, shares: int, d: date) -> Line:
    inst = scenario.ref.instruments[inst_id]
    issuer = scenario.ref.issuers[inst.issuer_id or ""].name
    return Line(issuer, "ADR" if inst.asset_class is AssetClass.ADR else "COM", inst.id,
                reported_value(shares, scenario.prices.close(inst.id, d)), shares)  # fmt: skip


def required_to_file(scenario: Scenario) -> dict[str, Any]:
    days = scenario.history.days
    ends = sorted({max(x for x in days if month_end(x) == month_end(d)) for d in days if month_end(d) <= QUARTER_END})
    values = {
        e.isoformat(): round(
            sum(sum(x for x in q if x > 0) * scenario.prices.close(i, e) for i, q in _positions(scenario, e).items())
        )
        for e in ends
    }
    return {
        "month_end_values_usd": values,
        "threshold_usd": THRESHOLD_USD,
        "required": max(values.values()) >= THRESHOLD_USD,
    }


def expected_lines(scenario: Scenario, d: date = QUARTER_END) -> list[Line]:
    lines = []
    for inst_id, quantities in _positions(scenario, d).items():
        longs = sum(q for q in quantities if q > 0)
        if longs <= 0:
            continue
        line = _line(scenario, inst_id, longs, d)
        if line.shares < DE_MINIMIS[0] and line.value_usd < DE_MINIMIS[1]:
            continue
        lines.append(line)
    return sorted(lines, key=lambda x: (x.issuer, x.identifier))


def as_run_lines(scenario: Scenario, d: date = QUARTER_END) -> tuple[list[Line], dict[str, set[str]]]:
    """The holdings report as the production job built it, and which lines each defect touched."""
    want = {line.key: line for line in expected_lines(scenario, d)}
    touched: dict[str, set[str]] = {x.id: set() for x in DEFECTS_13F}
    equities = sorted((v for v in want.values() if v.title_of_class == "COM"), key=lambda x: x.value_usd)
    unflagged = {x.key for x in equities[:2]}
    out = []
    for inst_id, quantities in sorted(_positions(scenario, d).items()):
        key = scenario.ref.instruments[inst_id].id
        if key in unflagged:
            touched["F1"].add(key)
            continue
        net = sum(quantities)
        if net <= 0:
            continue
        line = _line(scenario, inst_id, net, d)
        if net != sum(q for q in quantities if q > 0):
            touched["F3"].add(key)
        if line.title_of_class == "ADR":
            line = replace(line, value_usd=round(line.value_usd / 1000))
            touched["F2"].add(key)
        out.append(line)
    return sorted(out, key=lambda x: (x.issuer, x.identifier)), touched


def due_date(quarter_end: date = QUARTER_END) -> date:
    return US_SEC.roll_forward(quarter_end + timedelta(days=45))


# ---------------------------------------------------------------------------------------------- controls
def validate(lines: list[Line]) -> list[tuple[str, str]]:
    """Schema checks of the kind the filing system applies."""
    out, seen = [], set()
    for line in lines:
        if not is_valid_isin(line.identifier):
            out.append(("K1-IDENTIFIER", line.key))
        if line.value_usd < 0 or line.shares <= 0 or line.sh_prn not in ("SH", "PRN"):
            out.append(("K1-AMOUNT", line.key))
        if line.key in seen:
            out.append(("K1-DUPLICATE", line.key))
        seen.add(line.key)
    return out


def reconcile(lines: list[Line], book: list[Line]) -> list[tuple[str, str]]:
    """Against the book of record: every line present, every value and share count equal."""
    want, got = {x.key: x for x in book}, {x.key: x for x in lines}
    out = [("K2-MISSING", k) for k in sorted(set(want) - set(got))] + [
        ("K2-EXTRA", k) for k in sorted(set(got) - set(want))
    ]
    for key in sorted(set(want) & set(got)):
        if got[key].shares != want[key].shares:
            out.append(("K2-SHARES", key))
        if abs(got[key].value_usd - want[key].value_usd) > 1:
            out.append(("K2-VALUE", key))
    return out


def reasonableness(
    scenario: Scenario, lines: list[Line], d: date = QUARTER_END, tolerance: float = 0.05
) -> list[tuple[str, str]]:
    """Checks that need no book of record: does each line's value imply the market price?"""
    out = []
    for line in lines:
        price = scenario.prices.close(line.identifier, d)
        if line.shares and abs(line.value_usd / line.shares / price - 1) > tolerance:
            out.append(("K3-PRICE", line.key))
    return out


def evaluate(scenario: Scenario) -> dict[str, Any]:
    book = expected_lines(scenario)
    filed, touched = as_run_lines(scenario)
    findings = {"K1": validate(filed), "K2": reconcile(filed, book), "K3": reasonableness(scenario, filed)}
    rows = []
    for defect in DEFECTS_13F:
        by = sorted(
            control for control, items in findings.items() if any(key in touched[defect.id] for _, key in items)
        )
        rows.append(
            {"defect": defect.id, "title": defect.title, "lines_affected": len(touched[defect.id]), "detected_by": by}
        )
    book_value, filed_value = sum(x.value_usd for x in book), sum(x.value_usd for x in filed)
    return {
        "quarter_end": QUARTER_END.isoformat(), "due": due_date().isoformat(), "filing_test": required_to_file(scenario),
        "lines_book": len(book), "lines_as_run": len(filed), "value_book_usd": book_value, "value_as_run_usd": filed_value,
        "value_gap_pct": round(100 * (book_value - filed_value) / book_value, 3),
        "findings": {k: len(v) for k, v in findings.items()}, "defects": rows,
    }  # fmt: skip
