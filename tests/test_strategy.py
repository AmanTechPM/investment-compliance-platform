from __future__ import annotations

import json
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from icp import experiments
from icp.strategy import evidence, model, roadmap
from icp.strategy.evidence import Measured

ROOT = Path(__file__).resolve().parents[1]
REPORTS = {n: json.loads((ROOT / "reports" / f"{n}.json").read_text(encoding="utf-8")) for n in experiments.EVIDENCE}


@pytest.fixture(scope="module")
def inputs() -> model.Inputs:
    return model.load()


@pytest.fixture(scope="module")
def measured(scenario) -> dict[str, dict[str, Measured]]:
    return evidence.gather(REPORTS, scenario)


@pytest.fixture(scope="module")
def results(inputs, measured) -> list[dict]:
    return model.evaluate(inputs, measured)


def test_inputs_are_complete(inputs, measured) -> None:
    assert abs(sum(inputs.weights.values()) - 1) < 1e-9 and set(inputs.weights) == set(model.CRITERIA)
    for d in inputs.decisions:
        ids = [o.id for o in d.options]
        assert len(ids) == len(set(ids)) and set(ids) == set(measured[d.id])
        assert all(o.note and o.short and 1 <= o.coverage <= 5 and 1 <= o.exit <= 5 for o in d.options)
    assert {w["radar"] for w in inputs.work if w.get("radar")} <= {r["thread"] for r in REPORTS["radar"]["register"]}


def test_weights_must_add_up(tmp_path) -> None:
    text = (
        (ROOT / "src/icp/data/strategy.toml")
        .read_text(encoding="utf-8")
        .replace("effectiveness = 0.30", "effectiveness = 0.50", 1)
    )
    (tmp_path / "s.toml").write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="add up to 1"):
        model.load(tmp_path / "s.toml")


def test_candidates_are_run_on_the_same_tests(measured) -> None:
    pre = measured["pretrade"]
    assert "open: cds, convertible" in pre["buy"].facts and not pre["buy"].meets_standard
    assert pre["build"].effectiveness == 1.0 and pre["keep"].effectiveness < pre["buy"].effectiveness
    eligible = {d: {o for o, m in opts.items() if m.meets_standard} for d, opts in measured.items()}
    assert eligible == {
        "pretrade": {"build"},
        "disclosure": {"calendar", "dual"},
        "surveillance": {"hybrid", "build"},
        "reporting": {"hybrid", "build"},
        "radar": {"hybrid"},
        "pa": {"hybrid", "build"},
    }
    assert measured["disclosure"]["dual"].effectiveness > measured["disclosure"]["calendar"].effectiveness
    assert "73 alerts" in measured["surveillance"]["buy"].facts and "2 of 8" in measured["reporting"]["buy"].facts


def test_recommendations_are_always_eligible(inputs, measured, results) -> None:
    for d in results:
        options = {o["id"]: o for o in d["options"]}
        assert options[d["recommended"]]["meets_standard"]
        assert all(0 <= v <= 1 for o in d["options"] for v in o["scores"].values())
        assert abs(sum(d["wins_share"].values()) - 1) < 0.01
    cost_only = {c: 1.0 if c == "cost" else 0.0 for c in model.CRITERIA}
    for decision in inputs.decisions:
        best = model.ranking(decision, measured[decision.id], cost_only, inputs.years)[0][0]
        assert measured[decision.id][best].meets_standard  # the cheapest ineligible option never wins


def test_robustness_and_break_even(inputs, measured, results) -> None:
    by = {d["decision"]: d for d in results}
    assert by["pretrade"]["break_even_cost_factor"] is None and by["radar"]["wins_share"] == {"hybrid": 1.0}
    decision = next(d for d in inputs.decisions if d.id == "reporting")
    k = by["reporting"]["break_even_cost_factor"]
    best = by["reporting"]["recommended"]
    assert model.ranking(decision, measured["reporting"], inputs.weights, inputs.years, {best: k})[0][0] == best
    assert model.ranking(decision, measured["reporting"], inputs.weights, inputs.years, {best: k + 0.05})[0][0] != best
    again = model.robustness(decision, measured["reporting"], inputs.weights, inputs.years, seed=1_003)
    assert again == by["reporting"]["wins_share"]
    dominant = replace(
        decision.options[1], build=0.0, integrate=0.0, run=0.0, licence=0.01, months=0, change_days=1, exit=5
    )
    lopsided = replace(decision, options=(decision.options[0], dominant, decision.options[2]))
    assert model.break_even(lopsided, measured["reporting"], inputs.weights, inputs.years) == float("inf")


def test_portfolios(results) -> None:
    rows = {p["portfolio"]: p for p in model.portfolio(results)}
    cheapest, chosen, built = (
        rows["Cheapest option in each area"],
        rows["Recommended"],
        rows["Build wherever a build option exists"],
    )
    assert cheapest["cost_5y"] < chosen["cost_5y"] < built["cost_5y"]
    assert cheapest["standards_met"] < chosen["standards_met"] == built["standards_met"] == len(results)


def test_schedule_mechanics() -> None:
    start = date(2027, 1, 4)
    big = roadmap.Work("A", "big", 1, effort=4, cap=1, value=5)
    dated = roadmap.Work("B", "dated", 1, effort=2, cap=1, value=1, radar="X")
    plan = {
        p.work.id: p for p in roadmap.schedule([big, dated], {"B": date(2027, 3, 1)}, 1, start, urgent_slack_weeks=12)
    }
    assert plan["B"].finish == date(2027, 1, 15) and plan["A"].finish == date(2027, 2, 12)  # B was urgent: slack <= 12
    relaxed = {
        p.work.id: p for p in roadmap.schedule([big, dated], {"B": date(2027, 3, 1)}, 1, start, urgent_slack_weeks=0)
    }
    assert relaxed["A"].finish == date(2027, 1, 29) and not relaxed["B"].late
    assert roadmap.earliest_finish(roadmap.Work("C", "c", 1, effort=3, cap=2, value=1), start) == date(2027, 1, 15)
    stuck = roadmap.schedule([big], {}, 0, start, 12)
    assert stuck[0].finish is None and not stuck[0].late


def test_roadmap_against_the_radar_dates(results, inputs) -> None:
    rm = roadmap.plan(list(inputs.work), REPORTS["radar"]["register"], inputs.roadmap)
    assert [x["id"] for x in rm["too_late_for_any_team"]] == ["W01"]
    sizes = {s["engineers"]: s for s in rm["scenarios"]}
    assert all(not s["late"] for s in sizes.values())
    done = [sizes[n]["backlog_done"] for n in sorted(sizes)]
    assert done == sorted(done, reverse=True)
    assert rm["plan_for"] == rm["smallest_team_meeting_dates_and_target"]
    assert all(p["finish"] <= p["due"] for p in rm["plan"] if p["due"] and not p["too_late_for_any_team"])


def test_strategy_bench_needs_the_other_reports(tmp_path, scenario) -> None:
    with pytest.raises(FileNotFoundError, match="icp bench pretrade"):
        experiments._evidence(tmp_path, {})
    result = experiments.strategy(scenario, REPORTS)
    assert set(result) == {"inputs", "decisions", "portfolio", "roadmap"}


def test_the_claims_the_documents_make(results) -> None:
    by = {d["decision"]: d for d in results}
    picks = {d: by[d]["recommended"] for d in by}
    assert picks == {"pretrade": "build", "disclosure": "calendar", "surveillance": picks["surveillance"],
                     "reporting": "hybrid", "radar": "hybrid", "pa": "hybrid"}  # fmt: skip
    assert all(0.3 <= share <= 0.7 for share in by["surveillance"]["wins_share"].values())  # a close call
    assert by["disclosure"]["wins_share"]["calendar"] > 0.75  # the second vendor rarely earns its licence
    cheapest = next(p for p in model.portfolio(results) if p["portfolio"].startswith("Cheapest"))
    assert cheapest["standards_met"] <= len(results) // 2  # fails most standards
