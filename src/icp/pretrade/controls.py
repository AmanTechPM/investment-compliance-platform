"""Control tests for the restricted list, run every day against an engine.

* **Preventive**: for every active restricted entry, send a probe order in every instrument of the issuer through
  the engine, for every fund the entry covers, and check the restricted-list rule stops it.
* **Detective**: look for fills, in any instrument, of an issuer that was restricted for that fund on that day.

Running both against the legacy and the new engine measures the gap the new engine closes instead of asserting it.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, time
from typing import Any

from icp.firm.history import PositionBook
from icp.firm.model import Order, Side
from icp.pretrade.engine import PreTradeEngine
from icp.pretrade.rules import Outcome
from icp.scenario import Scenario

RESTRICTED_RULE = "FIRM-RESTRICTED"


def preventive(scenario: Scenario, engine: PreTradeEngine) -> dict[str, Any]:
    empty = PositionBook()
    probes = stopped = 0
    gaps: Counter[str] = Counter()
    gap_examples: list[dict[str, Any]] = []
    for d in scenario.history.days:
        for entry in scenario.lists.entries("restricted", d=d):
            funds = entry.funds or tuple(scenario.ref.funds)
            for inst in scenario.ref.instruments_of(entry.issuer_id):
                for fund in funds:
                    probes += 1
                    probe = Order(
                        f"PROBE-{probes:06d}",
                        datetime.combine(d, time(9, 0)),
                        d,
                        fund,
                        scenario.ref.funds[fund].desks[0],
                        "control-test",
                        inst.id,
                        Side.BUY,
                        1,
                        tag="probe",
                    )
                    decision = engine.check(probe, empty)
                    if any(r.rule_id == RESTRICTED_RULE and r.outcome is Outcome.BLOCK for r in decision.results):
                        stopped += 1
                    else:
                        gaps[inst.asset_class.value] += 1
                        if len(gap_examples) < 5:
                            gap_examples.append(
                                {
                                    "date": d.isoformat(),
                                    "entry": entry.id,
                                    "fund": fund,
                                    "instrument": inst.symbol,
                                    "asset_class": inst.asset_class.value,
                                }
                            )
    return {
        "engine": engine.settings.name,
        "probes": probes,
        "stopped": stopped,
        "gaps": sum(gaps.values()),
        "gaps_by_asset_class": dict(gaps),
        "examples": gap_examples,
    }


def detective(scenario: Scenario) -> list[dict[str, Any]]:
    """Fills in restricted issuers, by any instrument, on days they were restricted for the fund."""
    out = []
    for d, orders in scenario.history.orders_by_day().items():
        for order in orders:
            if scenario.history.status[order.id] != "filled":
                continue
            inst = scenario.ref.instruments[order.instrument_id]
            if inst.issuer_id is None:
                continue
            entry = scenario.lists.active("restricted", inst.issuer_id, d, order.fund_id)
            if entry is not None:
                out.append(
                    {
                        "date": d.isoformat(),
                        "order": order.id,
                        "fund": order.fund_id,
                        "instrument": inst.symbol,
                        "asset_class": inst.asset_class.value,
                        "entry": entry.id,
                    }
                )
    return out
