"""Backtest a rule change: replay last quarter's orders under the proposed rulebook and list what would change.

The impact is first-order: every order is checked against the positions the firm actually had, so later orders are
not re-simulated as if earlier ones had been stopped. That is the number a reviewer needs before approving a change
("which orders would this have stopped, and for whom?"), not a forecast of the portfolio.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from icp.firm.market import notional_usd
from icp.pretrade.engine import NEW, EngineSettings
from icp.pretrade.rules import RuleBook
from icp.scenario import Scenario


@dataclass
class BacktestResult:
    orders_checked: int
    changed: list[dict[str, Any]] = field(default_factory=list)

    def summary(self) -> dict[str, Any]:
        by_change = Counter(f"{c['before']} -> {c['after']}" for c in self.changed)
        return {
            "orders_checked": self.orders_checked,
            "orders_changed": len(self.changed),
            "by_change": dict(by_change),
            "by_fund": dict(Counter(c["fund"] for c in self.changed)),
            "notional_usd_affected": round(sum(c["notional_usd"] for c in self.changed)),
            "first": self.changed[0]["date"] if self.changed else None,
            "last": self.changed[-1]["date"] if self.changed else None,
        }


def backtest(
    scenario: Scenario, proposed: RuleBook, baseline: RuleBook | None = None, settings: EngineSettings = NEW
) -> BacktestResult:
    baseline = baseline or scenario.rulebook
    before_ids = {r.id: r for r in baseline}
    after_ids = {r.id: r for r in proposed}
    touched = [
        after_ids.get(i) or before_ids[i]
        for i in set(before_ids) | set(after_ids)
        if before_ids.get(i) != after_ids.get(i)
    ]
    funds = set(scenario.ref.funds) if any(not r.funds for r in touched) else {f for r in touched for f in r.funds}
    old, new = scenario.engine(settings, baseline), scenario.engine(settings, proposed)
    result = BacktestResult(0)
    for order, book, working in scenario.replay():
        if order.fund_id not in funds:
            continue
        result.orders_checked += 1
        a, b = old.check(order, book, working), new.check(order, book, working)
        if a.outcome != b.outcome:
            inst = scenario.ref.instruments[order.instrument_id]
            result.changed.append(
                {
                    "order": order.id,
                    "date": order.trade_date.isoformat(),
                    "fund": order.fund_id,
                    "instrument": inst.symbol,
                    "side": order.side.value,
                    "before": a.outcome.label,
                    "after": b.outcome.label,
                    "rules": b.rule_ids(),
                    "filled": scenario.history.status[order.id] == "filled",
                    "notional_usd": notional_usd(inst, order.quantity, scenario.prices, order.trade_date),
                }
            )
    return result
