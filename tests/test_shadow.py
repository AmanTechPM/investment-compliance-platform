from __future__ import annotations

from collections import Counter

from icp.pretrade import controls
from icp.pretrade.backtest import backtest
from icp.pretrade.engine import LEGACY, NEW
from icp.pretrade.rollout import Gate, assess
from icp.pretrade.shadow import EFFECTIVE_DATES, KNOWN_DIFFERENCES, Shadow, by_tag


def test_replay_reproduces_every_live_decision(shadow_report) -> None:
    assert shadow_report.orders == 9935 and shadow_report.replay_mismatches == []
    assert sum(shadow_report.new_outcomes.values()) == 9935


def test_each_planted_order_lands_in_its_category(shadow_report) -> None:
    tags = by_tag(shadow_report.disagreements)
    expected = {
        "P1 restricted issuer via ADR": ("new control", ["look-through"]),
        "P1 restricted issuer via option": ("new control", ["look-through"]),
        "P1 restricted issuer via CDS": ("new control", ["look-through"]),
        "P1 restricted issuer via convertible": ("new control", ["look-through"]),
        "P2 open orders": ("intended change", ["open orders"]),
        "P3 shares-outstanding source": ("data difference", ["shares outstanding"]),
        "P4 rounding": ("legacy defect", ["exact arithmetic"]),
    }
    for tag, (category, explained_by) in expected.items():
        assert [(r["category"], r["explained_by"]) for r in tags[tag]] == [(category, explained_by)], tag
    assert Counter(r["category"] for r in tags["P5 rule effective date"]) == {"unexplained": 3}
    assert {r["new"] for r in tags["P6 grey list"]} == {"review"}
    assert "fat finger (both block)" not in tags and "restricted equity (both block)" not in tags
    combos = [d for d in shadow_report.disagreements if d.category == "combination"]
    assert combos and all(d.explained_by == ["disclosure headroom", "open orders"] for d in combos)
    assert len(shadow_report.filled_but_blocked()) == 20 and len(shadow_report.blocked_but_passed()) == 3
    assert shadow_report.by_difference()["look-through"] == 4
    assert all(d.changes_routing == (d.new.blocking != d.live.blocking) for d in shadow_report.disagreements)
    assert shadow_report.disagreements[0].summary()["order"].startswith("ORD-")


def test_rollout_holds_the_desk_with_unexplained_disagreements(scenario, shadow_report) -> None:
    gates = assess(shadow_report)
    assert gates["credit"]["eligible_stage"] == "shadow" and "unexplained" in gates["credit"]["blockers"][0]
    assert {d: g["eligible_stage"] for d, g in gates.items() if d != "credit"} == dict.fromkeys(
        ["eu_equity", "india_equity", "macro", "quant", "us_equity"], "enforcing"
    )
    strict = assess(shadow_report, Gate(min_orders=1000, max_p99_ms=0.0001), signed_off=frozenset())
    assert strict["macro"]["eligible_stage"] == "shadow"
    assert strict["us_equity"]["eligible_stage"] == "advisory" and len(strict["us_equity"]["blockers"]) == 2
    after = Shadow(scenario, known=(*KNOWN_DIFFERENCES, EFFECTIVE_DATES)).run()
    assert after.by_category()["unexplained"] == 0 and after.by_category()["legacy defect"] == 4
    assert {g["eligible_stage"] for g in assess(after).values()} == {"enforcing"}


def test_backtest_lists_the_orders_a_change_would_have_stopped(scenario) -> None:
    unchanged = backtest(scenario, scenario.rulebook)
    assert unchanged.summary()["orders_changed"] == 0 and unchanged.summary()["first"] is None
    tighter = backtest(scenario, scenario.rulebook.with_changes("GEF-ISSUER-10", params={"max_pct_nav": 4.0}))
    summary = tighter.summary()
    assert summary["orders_checked"] == 3202 and summary["orders_changed"] > 10
    assert set(summary["by_fund"]) == {"GEF"} and summary["by_change"] == {"pass -> block": summary["orders_changed"]}
    assert all(c["rules"] == ["GEF-ISSUER-10"] for c in tighter.changed)


def test_restricted_list_control_tests(scenario) -> None:
    legacy, new = (
        controls.preventive(scenario, scenario.engine(LEGACY)),
        controls.preventive(scenario, scenario.engine(NEW)),
    )
    assert legacy["probes"] == new["probes"] > 0
    assert new["gaps"] == 0 and legacy["gaps"] > 0 and "equity" not in legacy["gaps_by_asset_class"]
    fills = controls.detective(scenario)
    assert sorted(f["asset_class"] for f in fills) == ["adr", "cds", "convertible", "option"]
