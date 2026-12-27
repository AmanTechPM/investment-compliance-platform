from __future__ import annotations

import json
from datetime import date

import httpx
import pytest

from icp.ai.client import ChatClient, LLMConfig
from icp.core.approvals import ApprovalQueue
from icp.core.audit import AuditLog
from icp.core.entitlements import PermissionDenied, Principal, Role
from icp.surveillance import detectors, harness
from icp.surveillance.cases import CalibrationChanges, CaseError, CaseManager
from icp.surveillance.summaries import FAULTY, LLMWriter, TemplateWriter, check, evaluate, facts

ANALYST = Principal("ana", Role.SURVEILLANCE_ANALYST)
SUPERVISOR = Principal("sam", Role.SURVEILLANCE_SUPERVISOR)


def test_month_shape_and_controls(month) -> None:
    assert len(month.days) == 21 and len(month.instruments) == 20 and len(month.cases) == 19
    assert all(month.received(feed, d) == month.controls[(feed, d)] for (feed, d) in month.controls)
    assert harness.completeness(month) == []
    assert month.bar_at(month.instruments[0], month.bars[(month.instruments[0], month.days[0])][5].ts) is not None
    with pytest.raises(KeyError):
        month.received("telex", month.days[0])


def test_defaults_catch_the_clear_cases(month, detector_run) -> None:
    card = harness.scorecard(month, detector_run.alerts())
    clear = {c.id for c in month.cases if c.strength == "clear"}
    caught = {c for d in detectors.DETECTORS for c in card[d]["caught"]}
    assert clear <= caught
    assert sorted({c.id for c in month.cases} - caught) == ["FR-3", "SP-4", "SP-5"]
    assert card["spoofing"]["precision_pct"] < 20 and card["wash"]["precision_pct"] == 100.0
    assert card["all"]["alerts"] == len(detector_run.alerts())


def test_sweeps_below_the_line_and_tuning(month, detector_run) -> None:
    spoof = harness.sweep(month, detector_run, "spoofing")
    alerts = [row["alerts"] for row in spoof]
    assert alerts == sorted(alerts, reverse=True)  # a higher ratio never adds alerts
    assert [r["caught"] for r in spoof if r["threshold"] == 4.5] == [5]
    front = harness.sweep(month, detector_run, "front_running")
    assert [r["caught"] for r in front if r["threshold"] == 4320] == [3]
    btl = harness.below_the_line(month, detector_run)
    assert btl["spoofing"]["planted_cases"] == ["SP-4", "SP-5"] and btl["front_running"]["planted_cases"] == []
    tuned = harness.tune(month, detector_run, 40)
    assert tuned["alerts"] <= 40 and tuned["caught"] >= 16
    assert all(lo <= tuned["thresholds"][d] <= hi for d, (lo, hi) in harness.POLICY_LIMITS.items())
    assert harness.tune(month, detector_run, 1)["feasible"] is False


def test_outages_are_caught_by_the_completeness_check(month) -> None:
    results = {o["outage"]: o for o in harness.outage_experiments(month)}
    assert results["cancels lost on 22 Sep"]["cases_lost"] == ["SP-2", "SP-3"]
    assert results["market data stops at 15:45 on 30 Sep"]["cases_lost"] == ["MC-1", "MC-2"]
    assert results["one broker's statements missing from 15 Sep"]["cases_lost"] == ["FR-2"]
    assert all(o["completeness_flagged"] for o in results.values())


def test_case_workflow_is_four_eyes(detector_run) -> None:
    alerts = detector_run.alerts()
    audit = AuditLog()
    cases = CaseManager(alerts, audit)
    with pytest.raises(PermissionDenied):
        cases.close_alert(alerts[0].id, Principal("t", Role.TRADER), "not my alert to close at all")
    with pytest.raises(CaseError, match="rationale"):
        cases.close_alert(alerts[0].id, ANALYST, "fine")
    cases.close_alert(alerts[0].id, ANALYST, "Quoting activity by the systematic fund; no layering")
    with pytest.raises(CaseError, match="already"):
        cases.escalate([alerts[0].id], ANALYST, "second thoughts about this one")
    with pytest.raises(CaseError, match="unknown"):
        cases.escalate(["AL-99999"], ANALYST, "this alert does not exist at all")
    with pytest.raises(CaseError, match="at least one"):
        cases.escalate([], ANALYST, "a case with no alerts in it")
    case = cases.escalate([alerts[1].id, alerts[2].id], ANALYST, "Two related alerts on the same account")
    cases.note(case.id, ANALYST, "requested the trader's order log")
    with pytest.raises(CaseError, match="four eyes"):
        cases.close_case(
            case.id, Principal("ana", Role.SURVEILLANCE_SUPERVISOR), "no further action", "looks fine to me now"
        )
    with pytest.raises(CaseError, match="outcome"):
        cases.close_case(case.id, SUPERVISOR, "shrug", "looks fine to me now really")
    cases.close_case(case.id, SUPERVISOR, "referred to compliance", "Pattern repeated over two days")
    with pytest.raises(CaseError, match="already closed"):
        cases.close_case(case.id, SUPERVISOR, "no further action", "closing it a second time")
    with pytest.raises(CaseError, match="unknown case"):
        cases.close_case("CASE-9999", SUPERVISOR, "no further action", "there is no such case here")
    assert audit.verify() == 4


def test_calibration_changes_need_approval() -> None:
    queue = ApprovalQueue(AuditLog())
    changes = CalibrationChanges(detectors.calibration(), queue)
    with pytest.raises(CaseError, match="unknown"):
        changes.propose({"spoofing": {"nope": 1}}, ANALYST, "a reason for it", {})
    request = changes.propose(
        {"spoofing": {"min_size_ratio": 8.0}}, ANALYST, "Cut false positives from quoting", {"recall": "17/19"}
    )
    assert changes.current["spoofing"]["min_size_ratio"] == 5.0
    queue.approve(request.id, SUPERVISOR)
    assert changes.current["spoofing"]["min_size_ratio"] == 8.0


def test_summaries_and_their_checks(month, detector_run) -> None:
    alerts = detector_run.alerts()
    assert evaluate(TemplateWriter(), alerts, month)["all_checks_pass_pct"] == 100.0
    passing = {w.name: evaluate(w, alerts, month)["all_checks_pass_pct"] for w in FAULTY}
    # Rounding that changes nothing, or a dropped sentence with no key fact in it, is not an error.
    assert all(v < 20.0 for v in passing.values())
    assert passing["adds a figure not in the evidence"] == passing["draws a conclusion"] == 0.0
    f = {"detector": "crosses", "deviation_bps": 44.3, "value_moved_usd": 6400, "qty": 40000, "time": "13:39:32"}
    assert check("GEF (PA-02, trader-us-1, US31) crossed 40,000 at 13:39:32, 44.3 bps away; USD 6,400 moved.", f).passed
    assert check("Moved USD 6.4 thousand at 44 bps.", f).passed
    bad = check("Moved USD 6,500 at 44.3 bps at 13:40:00. This was clearly front-running.", f)
    assert bad.unsupported == ["6,500", "13:40:00"] and bad.missing == ["value_moved_usd"] and bad.conclusions


def test_model_writer_is_checked_the_same_way(month, detector_run) -> None:
    alerts = [a for a in detector_run.alerts() if a.detector == "crosses"][:2]
    texts = [TemplateWriter().write(facts(alerts[0], month)), "It is clearly market abuse."]

    def handler(request: httpx.Request) -> httpx.Response:
        assert "do not recommend" in json.loads(request.content)["messages"][0]["content"].lower()
        return httpx.Response(200, json={"choices": [{"message": {"content": texts.pop(0)}}]})

    writer = LLMWriter(ChatClient(LLMConfig("https://llm.example/v1", "mock"), transport=httpx.MockTransport(handler)))
    result = evaluate(writer, alerts, month)
    assert result["writer"] == "model: mock" and result["all_checks_pass_pct"] == 50.0

    def failing(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    broken = LLMWriter(ChatClient(LLMConfig("https://llm.example/v1", "mock"), transport=httpx.MockTransport(failing)))
    assert evaluate(broken, alerts, month)["errors"] == 2


def test_detectors_skip_what_they_cannot_assess(month) -> None:
    gap = month.without(market_data=lambda b: b.ts.date() == date(2026, 9, 4))
    crosses = detectors.crosses(gap, detectors.DEFAULTS["crosses"])
    assert all(c.day != date(2026, 9, 4) for c in crosses)
    assert gap.bar_at(month.instruments[0], month.bars[(month.instruments[0], date(2026, 9, 4))][0].ts) is None
