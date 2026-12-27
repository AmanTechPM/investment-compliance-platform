"""Shadow mode: the new engine beside the live one, on every order, with each disagreement explained.

The live decision for each order is the one the legacy engine made, recorded in the history. The new engine checks
the same order on the same positions and open orders. A disagreement is explained by switching on, one at a time,
each documented difference between the engines: if the legacy engine plus that one difference reaches the new
engine's outcome, that difference explains it. If no single difference does but all of them together do, the
disagreement needs a combination. If even all documented differences together do not, it is unexplained: a
behaviour nobody wrote down, to be found before cutover.
"""

from __future__ import annotations

import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from itertools import combinations
from statistics import quantiles
from typing import Any

from icp.firm.model import Order
from icp.pretrade.engine import LEGACY, NEW, Decision, EngineSettings, PreTradeEngine
from icp.pretrade.rules import Outcome
from icp.scenario import Scenario


@dataclass(frozen=True)
class KnownDifference:
    name: str
    category: str
    change: dict[str, Any]
    description: str


KNOWN_DIFFERENCES = (
    KnownDifference(
        "look-through",
        "new control",
        {"look_through": True},
        "ADRs, options, convertibles and CDS count towards their issuer",
    ),
    KnownDifference(
        "grey list", "new control", {"grey_list": True}, "orders in grey-list issuers are held for compliance review"
    ),
    KnownDifference(
        "disclosure headroom",
        "new control",
        {"disclosure_checks": True},
        "warns before a reporting threshold and blocks before a legal holding limit",
    ),
    KnownDifference(
        "position limits",
        "new control",
        {"position_limits": True},
        "futures are aggregated across accounts and checked against position limits",
    ),
    KnownDifference(
        "open orders",
        "intended change",
        {"include_open_orders": True},
        "limits count today's open orders as well as yesterday's positions",
    ),
    KnownDifference(
        "shares outstanding",
        "data difference",
        {"shares_source": "reconciled"},
        "the reconciled two-vendor figure replaces vendor B",
    ),
    KnownDifference(
        "exact arithmetic",
        "legacy defect",
        {"exact_arithmetic": True},
        "the legacy engine rounded percentages to two decimals before comparing",
    ),
)
CATEGORIES = ("new control", "intended change", "data difference", "legacy defect", "combination", "unexplained")
# Found by investigating the unexplained disagreements: documenting it is what lets the credit desk move on.
EFFECTIVE_DATES = KnownDifference(
    "effective dates",
    "legacy defect",
    {"respect_effective_dates": True},
    "the legacy engine applied rules before their effective date",
)


@dataclass
class Disagreement:
    order: Order
    live: Decision
    new: Decision
    explained_by: list[str]
    category: str

    @property
    def stricter(self) -> bool:
        return self.new.outcome > self.live.outcome

    @property
    def changes_routing(self) -> bool:
        """Would the order's fate differ: reach the market under one engine but not the other?"""
        return self.new.blocking != self.live.blocking

    def summary(self) -> dict[str, Any]:
        o = self.order
        return {
            "order": o.id,
            "date": o.trade_date.isoformat(),
            "fund": o.fund_id,
            "desk": o.desk_id,
            "instrument": o.instrument_id,
            "side": o.side.value,
            "quantity": o.quantity,
            "tag": o.tag,
            "live": self.live.outcome.label,
            "new": self.new.outcome.label,
            "category": self.category,
            "explained_by": self.explained_by,
            "new_rules": self.new.rule_ids(),
            "live_rules": self.live.rule_ids(),
        }


@dataclass
class ShadowReport:
    orders: int
    replay_mismatches: list[str]
    disagreements: list[Disagreement]
    latency_ms: dict[str, float]
    orders_by_desk: dict[str, int]
    new_outcomes: Counter[str] = field(default_factory=Counter)

    def by_category(self) -> dict[str, int]:
        counts = Counter(d.category for d in self.disagreements)
        return {c: counts.get(c, 0) for c in CATEGORIES}

    def by_difference(self) -> dict[str, int]:
        counts: Counter[str] = Counter()
        for d in self.disagreements:
            for name in d.explained_by or [d.category]:
                counts[name] += 1
        return dict(counts.most_common())

    def filled_but_blocked(self) -> list[Disagreement]:
        """Orders that traded under the legacy engine but that the new engine would have stopped."""
        return [d for d in self.disagreements if not d.live.blocking and d.new.blocking]

    def blocked_but_passed(self) -> list[Disagreement]:
        return [d for d in self.disagreements if d.live.blocking and not d.new.blocking]

    def new_warnings(self) -> list[Disagreement]:
        return [d for d in self.disagreements if d.new.outcome is Outcome.WARN and d.live.outcome is Outcome.PASS]

    def by_desk(self) -> dict[str, dict[str, float]]:
        out: dict[str, dict[str, float]] = {}
        for desk, n in sorted(self.orders_by_desk.items()):
            mine = [d for d in self.disagreements if d.order.desk_id == desk]
            routing = [d for d in mine if d.changes_routing]
            out[desk] = {
                "orders": n,
                "disagreements": len(mine),
                "routing_changes": len(routing),
                "unexplained": sum(d.category == "unexplained" for d in mine),
                "routing_change_rate_pct": round(100 * len(routing) / n, 3) if n else 0.0,
            }
        return out


class Shadow:
    def __init__(
        self, scenario: Scenario, new: EngineSettings = NEW, known: tuple[KnownDifference, ...] = KNOWN_DIFFERENCES
    ) -> None:
        self.scenario, self.known = scenario, known
        self.legacy = scenario.engine(LEGACY)
        self.new = scenario.engine(new)
        self.trials: dict[str, PreTradeEngine] = {
            k.name: scenario.engine(replace(LEGACY, name=f"legacy+{k.name}", **k.change)) for k in known
        }
        documented: dict[str, Any] = {}
        for k in known:
            documented |= k.change
        self.documented = scenario.engine(replace(LEGACY, name="documented", **documented))

    def explain(self, order: Order, book: Any, working: list[Order], new: Decision) -> tuple[list[str], str]:
        explained = [k for k in self.known if self.trials[k.name].check(order, book, working).outcome == new.outcome]
        if explained:
            return [k.name for k in explained], explained[0].category
        for pair in combinations(self.known, 2):
            if self._pair(pair).check(order, book, working).outcome == new.outcome:
                return [k.name for k in pair], "combination"
        if self.documented.check(order, book, working).outcome == new.outcome:
            return [], "combination"
        return [], "unexplained"

    def _pair(self, pair: tuple[KnownDifference, KnownDifference]) -> PreTradeEngine:
        key = "+".join(k.name for k in pair)
        if key not in self.trials:
            self.trials[key] = self.scenario.engine(
                replace(LEGACY, name=f"legacy+{key}", **pair[0].change, **pair[1].change)
            )
        return self.trials[key]

    def run(self) -> ShadowReport:
        status = self.scenario.history.status
        mismatches: list[str] = []
        disagreements: list[Disagreement] = []
        timings: list[float] = []
        desks: Counter[str] = Counter()
        outcomes: Counter[str] = Counter()
        for order, book, working in self.scenario.replay():
            desks[order.desk_id] += 1
            live = self.legacy.check(order, book, working)
            if live.blocking != (status[order.id] != "filled"):
                mismatches.append(order.id)
            t0 = time.perf_counter()
            new = self.new.check(order, book, working)
            timings.append((time.perf_counter() - t0) * 1000)
            outcomes[new.outcome.label] += 1
            if new.outcome != live.outcome:
                explained_by, category = self.explain(order, book, working, new)
                disagreements.append(Disagreement(order, live, new, explained_by, category))
        cuts = quantiles(timings, n=100, method="inclusive")
        latency = {"p50": cuts[49], "p95": cuts[94], "p99": cuts[98], "max": max(timings)}
        return ShadowReport(
            len(timings), mismatches, disagreements, {k: round(v, 3) for k, v in latency.items()}, dict(desks), outcomes
        )


def by_tag(disagreements: list[Disagreement]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for d in disagreements:
        out[d.order.tag or "background"].append(d.summary())
    return dict(out)
