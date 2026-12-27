from __future__ import annotations

from datetime import date, timedelta

import pytest

from icp.core.calendars import US_MARKET
from icp.core.entitlements import Principal, Role, can
from icp.firm.model import AssetClass
from icp.pa.preclearance import DEFAULT_POLICY, GENERIC, POLICIES, Holdings, Outcome, PreClearance, Request
from icp.pa.replay import PROBING_ISSUERS, build_month, compare_policies, evaluate, replay

EMPLOYEE, ANALYST = Principal("emp-02", Role.EMPLOYEE), Principal("analyst-1", Role.COMPLIANCE_ANALYST)


@pytest.fixture(scope="module")
def pa_month(scenario, month):
    return build_month(scenario, month)


@pytest.fixture(scope="module")
def pa_result(pa_month) -> dict:
    return evaluate(pa_month)


def service(scenario, pa_month, holdings: Holdings | None = None) -> PreClearance:
    return PreClearance(
        DEFAULT_POLICY, scenario.ref, scenario.lists, pa_month.activity, holdings or Holdings(), pa_month.desks
    )


def ask(
    instrument: str, side: str = "buy", qty: int = 100, day: date = date(2026, 9, 15), emp: str = "emp-02"
) -> Request:
    return Request("T-1", US_MARKET.at(day, 11, 0), emp, f"PA-{emp[-2:]}", instrument, side, qty)


def test_policy_holding_period_steps_up_in_2027() -> None:
    assert (
        DEFAULT_POLICY.holding_period(date(2027, 1, 14)) == 30
        and DEFAULT_POLICY.holding_period(date(2027, 1, 15)) == 60
    )


def test_instruments_outside_the_firm(scenario, pa_month) -> None:
    pc = service(scenario, pa_month)
    assert pc.decide(ask("SYN-ETF-1")).outcome is Outcome.EXEMPT
    assert pc.decide(ask("SYN-GOVT-1")).outcome is Outcome.EXEMPT
    ipo = pc.decide(ask("SYN-IPO-1"))
    assert ipo.outcome is Outcome.REVIEW and ipo.reasons[0][0] == "new issue"
    assert pc.decide(ask("NO-SUCH-THING")).reasons[0][0] == "unknown instrument"
    approved = pc.decide(ask("SYN-STK-02", qty=250))
    assert approved.outcome is Outcome.APPROVED and approved.valid_until is not None
    assert approved.valid_until.hour == 23 and "250" in approved.message


def test_restricted_prohibited_and_short_sales_are_named(scenario, pa_month) -> None:
    pc = service(scenario, pa_month)
    option = next(i for i in scenario.ref.instruments_of("US08") if i.asset_class is AssetClass.OPTION)
    restricted = pc.decide(ask(option.id, day=date(2026, 9, 9)))
    assert restricted.outcome is Outcome.DENIED and "restricted list" in restricted.message
    assert scenario.ref.issuers["US08"].name in restricted.message
    cds = next(
        i for i in scenario.ref.instruments.values() if i.asset_class is AssetClass.CDS and i.issuer_id != "US08"
    )
    prohibited = pc.decide(ask(cds.id))
    assert prohibited.outcome is Outcome.DENIED and prohibited.reasons[0][0] in (
        "prohibited instrument",
        "restricted list",
    )
    short = pc.decide(ask(scenario.ref.equity_of("US30").id, side="sell"))
    assert short.outcome is Outcome.DENIED and "short sales" in short.message


def test_holding_period_applies_to_sales_and_rebuys(scenario, pa_month) -> None:
    holdings = Holdings()
    day = date(2026, 9, 15)
    holdings.add("emp-02", "SYN-STK-03", day - timedelta(days=10), 100)
    holdings.add("emp-02", "SYN-STK-04", day - timedelta(days=90), 100)
    holdings.add("emp-02", "SYN-STK-04", day - timedelta(days=5), -100)
    pc = service(scenario, pa_month, holdings)
    early = pc.decide(ask("SYN-STK-03", side="sell", day=day))
    assert early.outcome is Outcome.DENIED and "30 days" in early.message
    assert pc.decide(ask("SYN-STK-03", side="sell", day=day + timedelta(days=25))).outcome is Outcome.APPROVED
    assert pc.decide(ask("SYN-STK-04", day=day)).reasons[0] == ("holding period", "sold within the last 30 days")


def test_confidential_reasons_reach_compliance_only(scenario, pa_month) -> None:
    run = replay(pa_month)
    trade = next(t for t, c in pa_month.trade_flags.items() if c == "FR-1")
    decision = run.decisions[pa_month.request_for[trade]]
    assert decision.outcome is Outcome.DENIED and decision.message == GENERIC
    assert "reasons" not in decision.view(EMPLOYEE)
    assert decision.view(ANALYST)["reasons"] and "reasons" in decision.view(Principal("a", Role.AUDITOR))
    assert can(EMPLOYEE, "pa.request") and not can(EMPLOYEE, "pa.review")
    assert not can(Principal("t", Role.TRADER), "pa.exception.approve")


def test_every_planted_breach_is_caught_where_expected(pa_result) -> None:
    rows = {p["id"]: p for p in pa_result["planted"]}
    assert pa_result["planted_caught"] == len(rows) == 15
    for p in rows.values():
        layer = p["expected"].split()[0]
        assert any(c.startswith(layer) for c in p["caught_by"]), p
    assert rows["V3"]["caught_by"] == ["post-trade: outside the approval window"]
    assert rows["V4"]["caught_by"] == ["post-trade: quantity above approval"]
    assert pa_result["breaks_on_unplanted_trades"] == 0 and pa_result["unplanted_findings"] == {}
    assert [p["employee"] for p in pa_result["probing_alerts"]] == ["emp-05"]
    assert pa_result["probing_alerts"][0]["issuers_refused"] >= PROBING_ISSUERS
    assert pa_result["generic_denials"] > 0 and pa_result["denial_messages"] >= 3


def test_attestation_findings(pa_result) -> None:
    found = {(f["employee"], f["finding"].split(" (")[0]) for f in pa_result["attestation_findings"]}
    assert ("emp-12", "quarterly report missing") in found and ("emp-06", "quarterly report late") in found
    assert ("emp-11", "annual holdings report overdue") in found
    assert any(e == "emp-04" and "not in the quarterly report" in f for e, f in found)


def test_tighter_policies_approve_less_and_prevent_more(pa_month) -> None:
    rows = compare_policies(pa_month)
    assert [r["policy"] for r in rows] == [p.name for p in POLICIES]
    approved = [r["approved_pct"] for r in rows]
    prevented = [len(r["cases_prevented"]) for r in rows]
    assert approved == sorted(approved, reverse=True) and prevented == sorted(prevented)
    assert rows[0]["cases_prevented"] == ["TA-2"] and rows[1]["cases_prevented"] == ["FR-1", "FR-2", "TA-2"]
    assert prevented[2] == prevented[3] == 4 and approved[3] < approved[2]
