"""The model-testing harness: evidence that the detectors work, gathered the way a calibration review needs it.

* **Scorecard**: alerts, planted cases caught, and precision for each detector at a calibration.
* **Threshold sweeps**: how alert volume and recall move as each main threshold moves.
* **Below the line**: the candidates just short of each threshold, and any planted case among them.
* **Tuning under capacity**: the thresholds that catch the most planted cases within the alerts a team can review.
* **Completeness**: records received against the control totals each source sends, and gaps in market data.
* **Outage experiments**: remove part of a feed, as an outage would, and measure what the detectors then miss and
  whether the completeness check notices.

Planted cases are the ground truth. They make recall measurable, but they are not a sample of real abuse: recall here
says the detectors find these patterns, not how many real cases exist.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, time
from itertools import product
from typing import Any

from icp.surveillance.data import FEEDS, PlantedCase, SurveillanceData
from icp.surveillance.detectors import (
    DETECTORS,
    PRIMARY,
    Alert,
    Calibration,
    Candidate,
    DetectorRun,
    calibration,
    fires,
    run,
)

SWEEPS: dict[str, list[float]] = {
    "spoofing": [3, 4, 4.5, 5, 6, 8, 10, 12],
    "wash": [1, 2, 3, 4, 5],
    "marking_close": [10, 15, 18, 20, 25, 30, 40],
    "front_running": [15, 30, 60, 120, 240, 1440, 4320, 10080],
    "trading_ahead": [250_000, 500_000, 1_000_000, 2_000_000, 5_000_000, 10_000_000, 20_000_000, 30_000_000],
    "crosses": [2, 5, 8, 10, 15, 20, 30],
}


def caught_by(alerts: list[Alert], cases: list[PlantedCase]) -> dict[str, list[str]]:
    """Planted case id -> ids of the alerts of the right detector that share an event with it."""
    return {c.id: [a.id for a in alerts if a.detector == c.pattern and a.event_ids & c.event_ids] for c in cases}


def _is_true(a: Alert | Candidate, cases: list[PlantedCase]) -> bool:
    detector = a.detector
    return any(c.pattern == detector and a.event_ids & c.event_ids for c in cases)


def scorecard(data: SurveillanceData, alerts: list[Alert]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for name in DETECTORS:
        mine = [a for a in alerts if a.detector == name]
        cases = [c for c in data.cases if c.pattern == name]
        hits = caught_by(mine, cases)
        true = sum(_is_true(a, cases) for a in mine)
        out[name] = {
            "alerts": len(mine),
            "true_alerts": true,
            "cases": len(cases),
            "caught": sorted(k for k, v in hits.items() if v),
            "missed": sorted(k for k, v in hits.items() if not v),
            "recall_pct": round(100 * sum(bool(v) for v in hits.values()) / len(cases), 1) if cases else None,
            "precision_pct": round(100 * true / len(mine), 1) if mine else None,
        }
    total_cases = len(data.cases)
    caught = sum(len(v["caught"]) for v in out.values())
    out["all"] = {
        "alerts": len(alerts),
        "true_alerts": sum(v["true_alerts"] for v in out.values()),
        "cases": total_cases,
        "caught": caught,
        "recall_pct": round(100 * caught / total_cases, 1) if total_cases else None,
        "alerts_per_day": round(len(alerts) / len(data.days), 1),
    }
    return out


def _with(cal: Calibration, detector: str, value: float) -> Calibration:
    out = {k: dict(v) for k, v in cal.items()}
    out[detector][PRIMARY[detector][0]] = value
    return out


def sweep(
    data: SurveillanceData, detector_run: DetectorRun, detector: str, values: list[float] | None = None
) -> list[dict[str, Any]]:
    rows = []
    cases = [c for c in data.cases if c.pattern == detector]
    for value in values or SWEEPS[detector]:
        params = _with(detector_run.calibration, detector, value)[detector]
        fired = [c for c in detector_run.candidates[detector] if fires(c, params)]
        caught = [case.id for case in cases if any(c.event_ids & case.event_ids for c in fired)]
        true = sum(_is_true(c, cases) for c in fired)
        rows.append(
            {
                "threshold": value,
                "alerts": len(fired),
                "true_alerts": true,
                "caught": len(caught),
                "cases": len(cases),
                "missed": sorted({c.id for c in cases} - set(caught)),
            }
        )
    return rows


def below_the_line(data: SurveillanceData, detector_run: DetectorRun, band: float = 0.2) -> dict[str, dict[str, Any]]:
    """Candidates within ``band`` of each threshold on the quiet side, as a reviewer would sample them."""
    out = {}
    for detector, candidates in detector_run.candidates.items():
        name, direction = PRIMARY[detector]
        threshold = detector_run.calibration[detector][name]
        if direction == "higher":
            near = [c for c in candidates if threshold * (1 - band) <= c.score < threshold]
        else:
            near = [c for c in candidates if threshold < c.score <= threshold * (1 + band)]
        if detector == "trading_ahead":
            near = [c for c in near if c.features["account_kind"] == "fund"]
        cases = [
            case.id
            for case in data.cases
            if case.pattern == detector and any(c.event_ids & case.event_ids for c in near)
        ]
        out[detector] = {
            "threshold": threshold,
            "band_pct": band * 100,
            "candidates": len(near),
            "planted_cases": cases,
        }
    return out


# Bounds compliance sets on what tuning may choose. Without them the search overfits the planted cases: it would raise
# the trading-ahead threshold to just below the one planted fund case, which says nothing about the next case.
POLICY_LIMITS: dict[str, tuple[float, float]] = {
    "spoofing": (3, 10),
    "wash": (1, 3),
    "marking_close": (10, 30),
    "front_running": (60, 10080),
    "trading_ahead": (250_000, 5_000_000),
    "crosses": (2, 15),
}


def tune(
    data: SurveillanceData,
    detector_run: DetectorRun,
    capacity: int,
    limits: dict[str, tuple[float, float]] | None = None,
) -> dict[str, Any]:
    """The thresholds, one per detector from its sweep grid and within policy limits, that catch the most planted
    cases within ``capacity`` alerts (ties: fewer alerts). The search is exhaustive over the grids."""
    limits = POLICY_LIMITS if limits is None else limits
    options = {
        d: [
            r
            for r in sweep(data, detector_run, d)
            if limits.get(d, (-1e18, 1e18))[0] <= r["threshold"] <= limits.get(d, (-1e18, 1e18))[1]
        ]
        for d in DETECTORS
    }
    best: tuple[int, int, tuple[dict[str, Any], ...]] | None = None
    for combo in product(*options.values()):
        alerts = sum(r["alerts"] for r in combo)
        if alerts > capacity:
            continue
        caught = sum(r["caught"] for r in combo)
        if best is None or (caught, -alerts) > (best[0], -best[1]):
            best = (caught, alerts, combo)
    if best is None:
        return {"capacity": capacity, "feasible": False}
    chosen = dict(zip(options, best[2], strict=True))
    return {
        "capacity": capacity,
        "feasible": True,
        "alerts": best[1],
        "caught": best[0],
        "cases": len(data.cases),
        "recall_pct": round(100 * best[0] / len(data.cases), 1),
        "thresholds": {d: r["threshold"] for d, r in chosen.items()},
        "missed": sorted(m for r in chosen.values() for m in r["missed"]),
    }


# ---------------------------------------------------------------------------------------------- completeness
@dataclass(frozen=True)
class Gap:
    feed: str
    day: date
    expected: int
    received: int
    detail: str = ""


def completeness(data: SurveillanceData) -> list[Gap]:
    gaps = []
    for feed in FEEDS:
        for d in data.days:
            expected, received = data.controls.get((feed, d), 0), data.received(feed, d)
            if received != expected:
                missing = expected - received
                gaps.append(
                    Gap(feed, d, expected, received, f"{missing:,} record{'' if missing == 1 else 's'} missing")
                )
    for (inst, d), bars in sorted(data.bars.items()):
        if len(bars) < 390:
            missing = 390 - len(bars)
            gaps.append(
                Gap("market_data", d, 390, len(bars), f"{data.symbols.get(inst, inst)}: {missing} minutes missing")
            )
    return gaps


OUTAGES: dict[str, tuple[str, Callable[[SurveillanceData], SurveillanceData]]] = {
    "cancels lost on 22 Sep": (
        "The order system's drop copy lost every cancel message on 22 September.",
        lambda d: d.without(orders=lambda e: e.kind == "cancel" and e.day == date(2026, 9, 22)),
    ),
    "market data stops at 15:45 on 30 Sep": (
        "The market data feed stopped at 15:45 on the quarter-end day.",
        lambda d: d.without(market_data=lambda b: b.ts.date() == date(2026, 9, 30) and b.ts.time() >= time(15, 45)),
    ),
    "one broker's statements missing from 15 Sep": (
        "Personal-account statements from one broker (accounts PA-02 and PA-04) stopped arriving on 15 September.",
        lambda d: d.without(pa_trades=lambda x: x.account in ("PA-02", "PA-04") and x.day >= date(2026, 9, 15)),
    ),
}


def outage_experiments(data: SurveillanceData, cal: Calibration | None = None) -> list[dict[str, Any]]:
    cal = cal or calibration()
    baseline = scorecard(data, run(data, cal).alerts())
    out = []
    for name, (description, degrade) in OUTAGES.items():
        degraded = degrade(data)
        after = scorecard(degraded, run(degraded, cal).alerts())
        before_ids = {c for d in DETECTORS for c in baseline[d]["caught"]}
        lost = sorted(before_ids - {c for d in DETECTORS for c in after[d]["caught"]})
        gaps = completeness(degraded)
        out.append(
            {
                "outage": name,
                "description": description,
                "cases_caught_before": baseline["all"]["caught"],
                "cases_caught_after": after["all"]["caught"],
                "cases_lost": lost,
                "completeness_flagged": bool(gaps),
                "gaps": [{"feed": g.feed, "day": g.day.isoformat(), "detail": g.detail} for g in gaps[:5]],
                "gap_count": len(gaps),
            }
        )
    return out
