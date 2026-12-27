"""Measured evidence for each build-or-buy option, taken from the other products' benchmarks.

Each option is represented by a configuration whose behaviour the platform has measured on the same tests a real
candidate would face: the legacy engine and a candidate engine on the restricted-list probes, one vendor's
shares-outstanding data on the quarter's obligations, a surveillance package at its default thresholds against the
team's alert capacity, a reporting engine whose only controls are its own validation and the regulator's gateway, a
content feed tracked without threading, and pre-clearance that can see only the lists.

The candidates are invented to show the method. A real evaluation runs each shortlisted system on the same probes,
planted cases, replayed quarter, corpus and replayed month (see the vendor evaluation playbook). Effectiveness is a
number from 0 to 1 whose formula is stated per decision; ``meets_standard`` says whether the option meets the
control standard written in ``strategy.toml``.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date
from typing import Any

from icp.firm.model import AssetClass
from icp.pretrade.controls import preventive
from icp.pretrade.engine import NEW
from icp.scenario import Scenario

ALERT_CAPACITY = 40  # alerts a month the surveillance team can review (product 3)
FAST_DAYS = 2  # a reporting defect found within this many days counts as found quickly
STANDARD_DAYS = 7
CANDIDATE_LOOK_THROUGH = frozenset({AssetClass.ADR, AssetClass.OPTION})

Reports = dict[str, Any]


@dataclass(frozen=True)
class Measured:
    effectiveness: float
    meets_standard: bool
    facts: str


def _n(x: int) -> str:
    return f"{x:,}"


def pretrade(reports: Reports, scenario: Scenario) -> dict[str, Measured]:
    """Effectiveness: the share of restricted-list probes stopped."""
    tests = {t["engine"]: t for t in reports["pretrade"]["controls"]["preventive"]}
    fills = len(reports["pretrade"]["controls"]["detective_fills_in_restricted_issuers"])
    candidate = preventive(
        scenario, scenario.engine(replace(NEW, name="candidate", look_through=CANDIDATE_LOOK_THROUGH))
    )
    out = {}
    for option, test, extra in (
        ("keep", tests["legacy"], f"; {fills} fills in restricted issuers last quarter"),
        ("buy", candidate, ""),
        ("build", tests["new"], ""),
    ):
        open_classes = ", ".join(sorted(test["gaps_by_asset_class"])) or "none"
        out[option] = Measured(
            round(test["stopped"] / test["probes"], 3),
            test["gaps"] == 0,
            f"stopped {_n(test['stopped'])} of {_n(test['probes'])} probes; open: {open_classes}{extra}",
        )
    return out


def disclosure(reports: Reports) -> dict[str, Measured]:
    """Effectiveness: the average share of obligations right, with the corporate-actions calendar and without it
    (the stress case: the calendar misses an event and the vendors' own errors show through)."""
    total = reports["disclosure"]["obligations"]["total"]
    rows = {(v["source"], v["corporate_action_calendar"]): v for v in reports["disclosure"]["vendors"]}

    def right(row: dict[str, Any]) -> float:
        return 1 - (row["missed"] + row["false"]) / total

    def words(row: dict[str, Any]) -> str:
        return f"{row['missed']} missed, {row['false']} false, {row['for_review']} for review"

    out = {}
    for option, normal, stress in (
        ("buy", rows[("vendor_b", False)], rows[("vendor_b", False)]),
        ("calendar", rows[("vendor_b", True)], rows[("vendor_b", False)]),
        ("dual", rows[("dual", True)], rows[("dual", False)]),
    ):
        stressed = "" if normal is stress else f"; if the calendar misses an event: {words(stress)}"
        out[option] = Measured(
            round((right(normal) + right(stress)) / 2, 3),
            normal["missed"] == normal["false"] == 0,
            f"{words(normal)} of {total} obligations{stressed}",
        )
    return out


def surveillance(reports: Reports) -> dict[str, Measured]:
    """Effectiveness: the average of recall on planted cases among the alerts the team can review, and the share of
    data outages flagged. A package run as delivered has no completeness checks, so it flags none."""
    s = reports["surveillance"]
    clear = {c["id"] for c in s["cases"] if c["strength"] == "clear"}
    outages = s["outages"]
    defaults = s["defaults"]["scorecard"]["all"]
    missed_default = {m for card in s["defaults"]["scorecard"].values() for m in card.get("missed", [])}
    tuned = next(t for t in s["tuning"] if t["capacity"] == ALERT_CAPACITY)
    flagged = sum(o["completeness_flagged"] for o in outages)
    cases = defaults["cases"]

    def measured(alerts: int, caught: int, missed: set[str], outages_flagged: int) -> Measured:
        reviewable = min(1.0, ALERT_CAPACITY / alerts) if alerts else 1.0
        effectiveness = (caught / cases * reviewable + outages_flagged / len(outages)) / 2
        meets = alerts <= ALERT_CAPACITY and not (missed & clear) and outages_flagged == len(outages)
        facts = (
            f"{alerts} alerts a month for a team that can review {ALERT_CAPACITY}; {caught} of {cases} planted "
            f"cases; {outages_flagged} of {len(outages)} data outages flagged"
        )
        return Measured(round(effectiveness, 3), meets, facts)

    calibrated = measured(tuned["alerts"], tuned["caught"], set(tuned["missed"]), flagged)
    return {
        "buy": measured(defaults["alerts"], defaults["caught"], missed_default, 0),
        "hybrid": calibrated,
        "build": calibrated,
    }


def _days(start: str, found: str) -> int:
    return (date.fromisoformat(found) - date.fromisoformat(start)).days


def reporting(reports: Reports) -> dict[str, Measured]:
    """Effectiveness: the average of the share of planted defects found and the share found within two days."""
    rep = reports["reporting"]
    existing = set(rep["controls"]["existing"])
    defects = rep["defects"]

    def measured(controls: set[str] | None, label: str) -> Measured:
        days = []
        for d in defects:
            hits = [day for c, day in d["detected_by"].items() if controls is None or c in controls]
            days.append(_days(d["start"], min(hits)) if hits else None)
        found = [x for x in days if x is not None]
        fast = sum(1 for x in found if x <= FAST_DAYS)
        n = len(defects)
        meets = len(found) == n and all(x <= STANDARD_DAYS for x in found)
        facts = f"{label} found {len(found)} of {n} planted defects, {fast} within {FAST_DAYS} days"
        return Measured(round((len(found) / n + fast / n) / 2, 3), meets, facts)

    controls = measured(None, "the seven controls")
    return {"buy": measured(existing, "the engine's validation and the gateway"), "hybrid": controls, "build": controls}


def radar(reports: Reports) -> dict[str, Measured]:
    """Effectiveness: the average of threads found, rows that are not duplicates, and rows not falsely overdue."""
    pipelines = {p["pipeline"]: p for p in reports["radar"]["pipelines"]}
    reference, flat = pipelines["reference"], pipelines["no threading"]
    true_rows = reference["register_rows"]

    def measured(p: dict[str, Any]) -> Measured:
        duplicates = p["register_rows"] - true_rows
        effectiveness = (
            p["threads_recall"] + 1 - duplicates / p["register_rows"] + 1 - p["open_past_date"] / p["register_rows"]
        ) / 3
        meets = p["threads_recall"] == 1.0 and duplicates == 0 and p["open_past_date"] == 0
        facts = (
            f"threads recall {p['threads_recall']:.2f}; {duplicates} duplicate rows; {p['open_past_date']} open items "
            "that look overdue"
        )
        return Measured(round(effectiveness, 3), meets, facts)

    return {"buy": measured(flat), "hybrid": measured(reference)}


def personal_trading(reports: Reports) -> dict[str, Measured]:
    """Effectiveness: the share of the planted front-running and trading-ahead cases refused before the trade."""
    policies = {p["policy"]: p for p in reports["pa"]["policies"]}
    lists_only = policies["lists only"]
    default = policies[reports["pa"]["default_policy"]["policy"]]
    planted = 4

    def measured(p: dict[str, Any]) -> Measured:
        prevented = len(p["cases_prevented"])
        facts = f"prevents {prevented} of {planted} ({', '.join(p['cases_prevented'])}); approves {p['approved_pct']:g}% of requests"
        return Measured(round(prevented / planted, 3), prevented == planted, facts)

    decided = measured(default)
    return {"buy": measured(lists_only), "hybrid": decided, "build": decided}


def gather(reports: Reports, scenario: Scenario) -> dict[str, dict[str, Measured]]:
    return {
        "pretrade": pretrade(reports, scenario),
        "disclosure": disclosure(reports),
        "surveillance": surveillance(reports),
        "reporting": reporting(reports),
        "radar": radar(reports),
        "pa": personal_trading(reports),
    }
