"""The build-or-buy model: control standards first, then a weighted score, then how robust the answer is.

1. **Standard.** An option is eligible only if its measured evidence meets the decision's control standard. Cost
   cannot buy back a control that does not work.
2. **Score.** Each option gets a score from 0 to 1 on seven criteria. Effectiveness is measured. The other six come
   from stated assumptions, scored against the best option in the same decision: cost (cheapest five-year cost
   divided by this option's), coverage (1 to 5, divided by 5), agility (fewest days to make a change divided by this
   option's), time ((fewest months + 1) divided by (this option's + 1)), confidentiality (1 if sensitive data stays
   in the firm, less if it is shared with a vendor) and exit (1 to 5, divided by 5). The total is the weighted sum.
3. **Recommendation.** The eligible option with the highest total.
4. **Robustness.** The weights are drawn many times around the stated ones, and the model counts how often each
   eligible option wins. The break-even is the factor by which the recommended option's cost would have to grow
   before the runner-up won.
"""

from __future__ import annotations

import math
import random
import tomllib
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any

from icp.strategy.evidence import Measured

CRITERIA = ("effectiveness", "cost", "coverage", "agility", "time", "confidentiality", "exit")
DRAWS = 2_000
CONCENTRATION = 20.0  # higher keeps the drawn weights closer to the stated ones
MAX_FACTOR = 10.0


@dataclass(frozen=True)
class Option:
    id: str
    short: str
    label: str
    build: float
    integrate: float
    run: float
    licence: float
    months: int
    change_days: int
    data_in_house: float
    exit: int
    coverage: int
    note: str

    def cost(self, years: int) -> float:
        return self.build + self.integrate + years * (self.run + self.licence)


@dataclass(frozen=True)
class Decision:
    id: str
    product: int
    title: str
    standard: str
    options: tuple[Option, ...]


@dataclass(frozen=True)
class Inputs:
    years: int
    weights: dict[str, float]
    decisions: tuple[Decision, ...]
    roadmap: dict[str, Any]
    work: tuple[dict[str, Any], ...]


def load(path: str | Path | None = None) -> Inputs:
    if path is None:
        text = resources.files("icp.data").joinpath("strategy.toml").read_text(encoding="utf-8")
    else:
        text = Path(path).read_text(encoding="utf-8")
    raw = tomllib.loads(text)
    weights = {c: float(raw["weights"][c]) for c in CRITERIA}
    if abs(sum(weights.values()) - 1) > 1e-9:
        raise ValueError(f"weights must add up to 1, not {sum(weights.values())}")
    decisions = tuple(
        Decision(d["id"], d["product"], d["title"], d["standard"], tuple(Option(**o) for o in d["option"]))
        for d in raw["decision"]
    )
    return Inputs(raw["years"], weights, decisions, raw["roadmap"], tuple(raw["work"]))


def scores(
    decision: Decision, evidence: dict[str, Measured], years: int, factor: dict[str, float] | None = None
) -> dict[str, dict[str, float]]:
    factor = factor or {}
    cost = {o.id: o.cost(years) * factor.get(o.id, 1.0) for o in decision.options}
    cheapest, fastest = min(cost.values()), min(o.months for o in decision.options)
    nimblest = min(o.change_days for o in decision.options)
    return {
        o.id: {
            "effectiveness": evidence[o.id].effectiveness,
            "cost": cheapest / cost[o.id],
            "coverage": o.coverage / 5,
            "agility": nimblest / o.change_days,
            "time": (fastest + 1) / (o.months + 1),
            "confidentiality": o.data_in_house,
            "exit": o.exit / 5,
        }
        for o in decision.options
    }


def total(criteria: dict[str, float], weights: dict[str, float]) -> float:
    return sum(weights[c] * criteria[c] for c in CRITERIA)


def ranking(
    decision: Decision,
    evidence: dict[str, Measured],
    weights: dict[str, float],
    years: int,
    factor: dict[str, float] | None = None,
) -> list[tuple[str, float]]:
    """Eligible options, best first (ties go to the cheaper option)."""
    s = scores(decision, evidence, years, factor)
    eligible = [o for o in decision.options if evidence[o.id].meets_standard]
    ranked = sorted(eligible, key=lambda o: (-round(total(s[o.id], weights), 9), o.cost(years), o.id))
    return [(o.id, total(s[o.id], weights)) for o in ranked]


def _draw(rng: random.Random, weights: dict[str, float]) -> dict[str, float]:
    raw = {c: rng.gammavariate(CONCENTRATION * w, 1.0) if w > 0 else 0.0 for c, w in weights.items()}
    norm = sum(raw.values())
    return {c: v / norm for c, v in raw.items()}


def robustness(
    decision: Decision, evidence: dict[str, Measured], weights: dict[str, float], years: int, seed: int
) -> dict[str, float]:
    """Share of weight draws each eligible option wins."""
    rng = random.Random(seed)
    wins = dict.fromkeys((o.id for o in decision.options if evidence[o.id].meets_standard), 0)
    if len(wins) < 2:
        return dict.fromkeys(wins, 1.0)
    for _ in range(DRAWS):
        best = ranking(decision, evidence, _draw(rng, weights), years)[0][0]
        wins[best] += 1
    return {k: round(v / DRAWS, 3) for k, v in wins.items()}


def break_even(
    decision: Decision, evidence: dict[str, Measured], weights: dict[str, float], years: int
) -> float | None:
    """How many times its estimated cost the recommended option could cost before the runner-up wins. ``None`` when
    there is no eligible runner-up; ``inf`` when it still wins at ``MAX_FACTOR`` times."""
    ranked = ranking(decision, evidence, weights, years)
    if len(ranked) < 2:
        return None
    best = ranked[0][0]

    def still_wins(k: float) -> bool:
        return ranking(decision, evidence, weights, years, {best: k})[0][0] == best

    if still_wins(MAX_FACTOR):
        return float("inf")
    low, high = 1.0, MAX_FACTOR
    for _ in range(40):
        mid = (low + high) / 2
        low, high = (mid, high) if still_wins(mid) else (low, mid)
    return math.floor(low * 100) / 100  # rounded down, so the recommendation still wins at the reported factor


def _factor(value: float | None) -> float | str | None:
    return f"more than {MAX_FACTOR:g}" if value == float("inf") else value


def evaluate(inputs: Inputs, evidence: dict[str, dict[str, Measured]]) -> list[dict[str, Any]]:
    out = []
    for i, decision in enumerate(inputs.decisions):
        ev = evidence[decision.id]
        s = scores(decision, ev, inputs.years)
        ranked = ranking(decision, ev, inputs.weights, inputs.years)
        out.append(
            {
                "decision": decision.id,
                "product": decision.product,
                "title": decision.title,
                "standard": decision.standard,
                "options": [
                    {
                        "id": o.id,
                        "short": o.short,
                        "label": o.label,
                        "note": o.note,
                        "effectiveness": ev[o.id].effectiveness,
                        "meets_standard": ev[o.id].meets_standard,
                        "evidence": ev[o.id].facts,
                        "cost_5y": round(o.cost(inputs.years), 2),
                        "months": o.months,
                        "change_days": o.change_days,
                        "coverage": o.coverage,
                        "scores": {c: round(v, 3) for c, v in s[o.id].items()},
                        "total": round(total(s[o.id], inputs.weights), 3),
                    }
                    for o in decision.options
                ],
                "recommended": ranked[0][0] if ranked else None,
                "runner_up": ranked[1][0] if len(ranked) > 1 else None,
                "wins_share": robustness(decision, ev, inputs.weights, inputs.years, seed=1_000 + i),
                "break_even_cost_factor": _factor(break_even(decision, ev, inputs.weights, inputs.years)),
            }
        )
    return out


def portfolio(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Three ways to choose across all decisions, compared on five-year cost and control standards met."""

    def pick(rule: str, d: dict[str, Any]) -> dict[str, Any]:
        options = {o["id"]: o for o in d["options"]}
        if rule == "cheapest":
            return min(d["options"], key=lambda o: (o["cost_5y"], o["id"]))
        if rule == "build" and "build" in options:
            return options["build"]
        return options[d["recommended"]]

    out = []
    for rule, label in (
        ("cheapest", "Cheapest option in each area"),
        ("recommended", "Recommended"),
        ("build", "Build wherever a build option exists"),
    ):
        chosen = [pick(rule, d) for d in results]
        out.append(
            {
                "portfolio": label,
                "choices": [f"{d['product']}. {c['short']}" for d, c in zip(results, chosen, strict=True)],
                "cost_5y": round(sum(c["cost_5y"] for c in chosen), 2),
                "standards_met": sum(c["meets_standard"] for c in chosen),
                "decisions": len(chosen),
            }
        )
    return out
