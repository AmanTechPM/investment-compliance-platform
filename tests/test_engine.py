from __future__ import annotations

from datetime import date, datetime

import pytest

from icp.core.approvals import ApprovalQueue
from icp.core.audit import AuditLog
from icp.core.entitlements import Principal, Role
from icp.firm.history import PositionBook
from icp.firm.model import Locate, Order, Side
from icp.pretrade.engine import LEGACY, NEW, OverrideError, exceeds
from icp.pretrade.lists import LocateBook
from icp.pretrade.rules import Outcome

TRADER = Principal("trader-us-1", Role.TRADER)
OFFICER = Principal("olu", Role.COMPLIANCE_OFFICER)


def planted(scenario, tag: str):
    return next(x for x in scenario.replay() if x[0].tag == tag)


def order(scenario, fund: str, symbol: str, side: Side, qty: int, d: date, oid: str = "T-1") -> Order:
    inst = next(i for i in scenario.ref.instruments.values() if i.symbol == symbol)
    return Order(
        oid, datetime(d.year, d.month, d.day, 10), d, fund, scenario.ref.funds[fund].desks[0], "t", inst.id, side, qty
    )


def test_look_through_and_role_aware_views(scenario) -> None:
    o, book, working = planted(scenario, "P1 restricted issuer via ADR")
    assert scenario.engine(LEGACY).check(o, book, working).outcome is Outcome.PASS
    decision = scenario.engine(NEW).check(o, book, working)
    assert decision.outcome is Outcome.BLOCK and decision.blocking and decision.rule_ids() == ["FIRM-RESTRICTED"]
    trader_view, officer_view = decision.view(TRADER), decision.view(OFFICER)
    assert "via adr" not in trader_view["results"][0]["message"] and "source" not in trader_view["results"][0]
    assert "via adr" in officer_view["results"][0]["message"]


def test_grey_list_is_never_named_to_the_front_office(scenario) -> None:
    o, book, working = planted(scenario, "P6 grey list")
    decision = scenario.engine().check(o, book, working)
    assert decision.outcome is Outcome.REVIEW
    shown = decision.view(TRADER)["results"]
    assert shown == [{"rule": None, "outcome": "review", "message": "Held for compliance review"}]
    assert decision.view(OFFICER)["results"][0]["rule"] == "FIRM-GREY"


def test_open_orders_rounding_and_shares_source(scenario) -> None:
    for tag, legacy_outcome, new_rule in (
        ("P2 open orders", Outcome.PASS, "GEF-ISSUER-10"),
        ("P3 shares-outstanding source", Outcome.PASS, "FIRM-OWN-14.9"),
        ("P4 rounding", Outcome.PASS, "EOF-UCITS-10"),
    ):
        o, book, working = planted(scenario, tag)
        assert scenario.engine(LEGACY).check(o, book, working).outcome is legacy_outcome
        decision = scenario.engine().check(o, book, working)
        assert decision.outcome is Outcome.BLOCK and new_rule in decision.rule_ids()
    assert exceeds(10.004, 100, 10, exact=True) and not exceeds(10.004, 100, 10, exact=False)
    assert exceeds(1, 0, 10, exact=True)


def test_effective_dates_and_reductions(scenario) -> None:
    o, book, working = planted(scenario, "P5 rule effective date")
    assert scenario.engine(LEGACY).check(o, book, working).rule_ids() == ["CRD-ISSUER-5"]
    assert scenario.engine().check(o, book, working).outcome is Outcome.PASS
    d = date(2026, 9, 22)
    inst = scenario.ref.equity_of("US03").id
    big = PositionBook({("GEF", inst): 50_000_000})
    sell = order(scenario, "GEF", "US03", Side.SELL, 10_000, d)
    assert "GEF-ISSUER-10" not in scenario.engine().check(sell, big).rule_ids()


def test_locates_count_todays_earlier_shorts(scenario) -> None:
    d = date(2026, 9, 3)
    locates = LocateBook([Locate("L-1", "QNT", scenario.ref.equity_of("US40").id, d, 10_000, "lender-a.example")])
    engine = scenario.engine()
    engine.locates = locates
    first = order(scenario, "QNT", "US40", Side.SHORT, 8_000, d, "S-1")
    second = order(scenario, "QNT", "US40", Side.SHORT, 8_000, d, "S-2")
    assert "FIRM-LOCATE" not in engine.check(first, PositionBook()).rule_ids()
    assert "FIRM-LOCATE" in engine.check(second, PositionBook(), [first]).rule_ids()
    legacy = scenario.engine(LEGACY)
    legacy.locates = locates
    assert "FIRM-LOCATE" not in legacy.check(second, PositionBook(), [first]).rule_ids()


def test_overrides_only_for_overridable_blocks(scenario) -> None:
    o, book, working = planted(scenario, "fat finger (both block)")
    engine = scenario.engine()
    decision = engine.check(o, book, working)
    assert "FIRM-FAT-FINGER" in decision.rule_ids()
    queue = ApprovalQueue(AuditLog())
    engine.overrides.register(queue)
    with pytest.raises(OverrideError, match="did not block"):
        engine.overrides.request(queue, TRADER, decision, "FIRM-RESTRICTED", "client needs this filled today")
    request = engine.overrides.request(queue, TRADER, decision, "FIRM-FAT-FINGER", "block trade agreed with the PM")
    queue.approve(request.id, OFFICER)
    again = engine.check(o, book, working)
    assert any(r.overridden for r in again.results) and "FIRM-FAT-FINGER" not in again.rule_ids()
    restricted, b2, w2 = planted(scenario, "P1 restricted issuer via ADR")
    blocked = engine.check(restricted, b2, w2)
    with pytest.raises(OverrideError, match="hard limit"):
        engine.overrides.request(queue, TRADER, blocked, "FIRM-RESTRICTED", "client needs this filled today")


def test_headroom_blocks_hard_limits_and_warns_on_thresholds(scenario) -> None:
    hits = scenario.headroom
    d = date(2026, 8, 12)
    inst = scenario.ref.equity_of("IN07").id
    so = scenario.shares.value("IN07", d)
    pre = {("IN1", inst): int(so * 0.098)}

    def pre_fn(f: str, i: str) -> int:
        return pre.get((f, i), 0)

    def post_fn(f: str, i: str) -> int:
        return pre_fn(f, i) + (int(so * 0.003) if (f, i) == ("IN2", inst) else 0)

    result = hits.ownership_hits("IN07", "IN2", pre_fn, post_fn, d)
    assert any(h.hard_limit and h.regime == "India FPI limit" for h in result)
    us = scenario.ref.equity_of("US40").id
    so_us = scenario.shares.value("US40", d)
    warn = hits.ownership_hits(
        "US40", "GEF", lambda f, i: 0, lambda f, i: int(so_us * 0.051) if (f, i) == ("GEF", us) else 0, d
    )
    assert [h.regime for h in warn] == ["US 13G"] and not warn[0].hard_limit
