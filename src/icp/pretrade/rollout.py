"""Desk-by-desk rollout gates, computed from the shadow run.

Stages:

* **shadow**: the new engine decides nothing; its results are only logged.
* **advisory**: traders see the new engine's result next to the legacy decision; the legacy engine still decides.
* **enforcing**: the new engine decides; the legacy engine keeps running in reverse shadow for a period.

A desk moves to advisory once enough of its orders have been seen in shadow and none of its disagreements is
unexplained. It moves to enforcing once compliance has signed off every category of disagreement on the desk and the
engine's latency is within budget. A disagreement nobody can explain always holds a desk in shadow.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from icp.pretrade.shadow import ShadowReport

STAGES = ("shadow", "advisory", "enforcing")
DEFAULT_SIGNED_OFF = frozenset({"new control", "intended change", "data difference", "legacy defect", "combination"})


@dataclass(frozen=True)
class Gate:
    min_orders: int = 100
    max_unexplained: int = 0
    max_p99_ms: float = 25.0


def assess(
    report: ShadowReport, gate: Gate | None = None, signed_off: frozenset[str] = DEFAULT_SIGNED_OFF
) -> dict[str, dict[str, Any]]:
    gate = gate or Gate()
    out: dict[str, dict[str, Any]] = {}
    for desk, stats in report.by_desk().items():
        to_advisory: list[str] = []
        to_enforcing: list[str] = []
        if stats["orders"] < gate.min_orders:
            to_advisory.append(f"only {stats['orders']} orders seen in shadow (gate: {gate.min_orders})")
        if stats["unexplained"] > gate.max_unexplained:
            to_advisory.append(f"{int(stats['unexplained'])} unexplained disagreement(s): find the cause first")
        pending = sorted({d.category for d in report.disagreements if d.order.desk_id == desk} - signed_off)
        pending = [c for c in pending if c != "unexplained"]
        if pending:
            to_enforcing.append(f"awaiting compliance sign-off: {', '.join(pending)}")
        if report.latency_ms["p99"] > gate.max_p99_ms:
            to_enforcing.append(f"p99 latency {report.latency_ms['p99']} ms is above the {gate.max_p99_ms} ms budget")
        stage = "shadow" if to_advisory else "advisory" if to_enforcing else "enforcing"
        out[desk] = {"eligible_stage": stage, "blockers": to_advisory + to_enforcing, **stats}
    return out
