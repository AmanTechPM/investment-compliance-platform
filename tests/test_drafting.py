from __future__ import annotations

import json
from datetime import date

import httpx
import pytest

from icp.ai.client import ChatClient, LLMConfig
from icp.core.approvals import ApprovalQueue
from icp.core.audit import AuditLog
from icp.core.entitlements import PermissionDenied, Principal, Role
from icp.pretrade.drafting import (
    VARIANTS,
    Clause,
    Evaluator,
    LLMDrafter,
    ReferenceDrafter,
    RuleChangeQueue,
    load_clauses,
    percentages,
    to_rule,
)
from icp.pretrade.rules import RuleError


@pytest.fixture(scope="module")
def evaluator(scenario) -> Evaluator:
    return Evaluator(scenario)


def test_clause_set() -> None:
    clauses = load_clauses()
    assert len(clauses) == 20 and sum(c.expected is None for c in clauses) == 4
    assert all(c.manual_control for c in clauses if c.expected is None)


def test_percentage_reading() -> None:
    assert percentages("not more than ten per cent of NAV") == [10.0]
    assert percentages("750 basis points") == [7.5]
    assert percentages("one quarter of the Fund's net asset value") == [25.0]
    assert percentages("more than 5% ... may not exceed 40% of its net assets") == [5.0, 40.0]


def test_reference_drafter_passes_every_clause(evaluator) -> None:
    summary = evaluator.run(ReferenceDrafter()).summary()
    assert summary["correct"] == 20 and summary["exact_match_pct"] == 100.0


@pytest.mark.parametrize(
    ("name", "failed"),
    [
        (
            "reads 10% as 0.1%",
            {"C01", "C02", "C04", "C05", "C06", "C07", "C08", "C09", "C10", "C12", "C14", "C15", "C16"},
        ),
        ("drops exclusions", {"C04", "C16"}),
        ("uses the document's funds", {"C10"}),
        ("ignores effective dates", {"C08", "C09"}),
        ("always blocks", {"C07"}),
        ("never declines", {"N01", "N02", "N03", "N04"}),
        ("lists every fund instead of all funds", set()),
    ],
)
def test_the_evaluation_catches_each_systematic_mistake(evaluator, name: str, failed: set[str]) -> None:
    variant = next(v for v in VARIANTS if v.name == name)
    summary = evaluator.run(variant).summary()
    assert set(summary["failed_clauses"]) == failed
    if variant.harmless:
        assert summary["exact_match_pct"] < 100.0 == summary["behaviour_correct_pct"]


def test_invalid_drafts_and_dates(evaluator) -> None:
    clause = evaluator.clauses[0]
    with pytest.raises(RuleError):
        to_rule(clause, {**clause.expected, "effective_from": "first of January"})
    rule = to_rule(clause, {**clause.expected, "effective_from": "2024-01-01", "effective_to": None})
    assert rule.effective_from == date(2024, 1, 1) and rule.source.startswith(clause.document)


def model(replies: list[dict | str]) -> ChatClient:
    queue = list(replies)

    def handler(request: httpx.Request) -> httpx.Response:
        reply = queue.pop(0)
        if reply == "error":
            return httpx.Response(503)
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(reply)}}]})

    return ChatClient(LLMConfig("https://llm.example/v1", "mock"), transport=httpx.MockTransport(handler))


def test_model_backed_drafter_is_judged_the_same_way(scenario) -> None:
    clauses = [c for c in load_clauses() if c.id in ("C01", "C04", "N01")]
    c01, c04, n01 = clauses
    good = {**c01.expected, "effective_from": "2024-01-01"}
    no_exclusion = {**c04.expected, "params": {"max_pct_nav": 35}, "effective_from": "2024-01-01"}
    drafter = LLMDrafter(model([{"rule": good}, {"rule": no_exclusion}, {"rule": None, "reason": "a duty"}]))
    assert drafter.name == "model: mock" and "issuer_concentration" in drafter.system
    report = Evaluator(scenario, clauses).run(drafter)
    assert [r.verdict for r in report.results] == ["correct", "wrong rule", "correct"]
    broken = Evaluator(scenario, [c01, n01]).run(LLMDrafter(model(["error", {"rule": {"type": "nope"}}])))
    assert [r.verdict for r in broken.results] == ["error", "drafted, should decline"]
    invalid = Evaluator(scenario, [c01]).run(LLMDrafter(model([{"rule": {"type": "sector_cap", "params": {}}}])))
    assert invalid.results[0].verdict == "invalid rule"
    declined = Evaluator(scenario, [c01]).run(LLMDrafter(model([{"rule": None}])))
    assert declined.results[0].verdict == "declined, should draft"


def test_drafts_go_live_only_after_approval(scenario) -> None:
    clause: Clause = load_clauses()[0]
    queue = ApprovalQueue(AuditLog())
    changes = RuleChangeQueue(scenario.rulebook, queue)
    rule = to_rule(clause, clause.expected)
    with pytest.raises(PermissionDenied):
        changes.propose(rule, Principal("t", Role.TRADER), "from the prospectus", {})
    request = changes.propose(
        rule, Principal("ana", Role.COMPLIANCE_ANALYST), "Drafted from the prospectus", {"verdict": "correct"}
    )
    assert "DRAFT-C01" not in [r.id for r in changes.rulebook]
    queue.approve(request.id, Principal("olu", Role.COMPLIANCE_OFFICER))
    assert "DRAFT-C01" in [r.id for r in changes.rulebook]
