from __future__ import annotations

from datetime import date

import pytest

from icp.core.approvals import ApprovalError, ApprovalQueue
from icp.core.audit import AuditLog
from icp.core.entitlements import PermissionDenied, Principal, Role
from icp.disclosure.filings import FilingDesk
from icp.disclosure.limits import PositionLimits
from icp.disclosure.monitor import DisclosureMonitor, MonitorConfig, score
from icp.disclosure.regimes import (
    IndiaFpiLimit,
    IndiaSast,
    Point,
    Schedule13D,
    Schedule13G,
    cause_of,
    eu_short_selling,
    uk_short_selling,
)

SO = 100_000_000


def p(d: date, pct: float, so: int = SO) -> Point:
    return Point(d, round(so * pct / 100), so)


class Test13G:
    def test_quarter_end_initial_filing_rolls_off_the_weekend(self) -> None:
        obs = Schedule13G().run(
            "X", "firm", p(date(2026, 6, 30), 4), [p(date(2026, 7, 31), 6), p(date(2026, 9, 30), 5.4)]
        )
        assert [(o.kind, o.deadline.strftime("%Y-%m-%d %H:%M")) for o in obs] == [
            ("initial filing", "2026-11-16 22:00")
        ]

    def test_above_five_only_inside_the_quarter_needs_nothing(self) -> None:
        assert (
            Schedule13G().run(
                "X", "firm", p(date(2026, 6, 30), 4), [p(date(2026, 7, 31), 6), p(date(2026, 9, 30), 4.9)]
            )
            == []
        )

    def test_exactly_five_percent_is_not_above_five(self) -> None:
        assert Schedule13G().run("X", "firm", p(date(2026, 6, 30), 0), [p(date(2026, 9, 30), 5)]) == []

    def test_above_ten_at_a_month_end_and_the_earlier_deadline(self) -> None:
        obs = Schedule13G().run("X", "firm", p(date(2026, 6, 30), 6), [p(date(2026, 8, 31), 10.3)])
        assert [(o.kind, o.deadline.date()) for o in obs] == [("amendment", date(2026, 9, 8))]
        first = Schedule13G().run(
            "X", "firm", p(date(2026, 6, 30), 0), [p(date(2026, 9, 30), 6), p(date(2026, 10, 31), 11)]
        )
        assert (
            len(first) == 1 and first[0].deadline.date() == date(2026, 11, 6) and "brought forward" in first[0].detail
        )
        direct = Schedule13G().run("X", "firm", p(date(2026, 6, 30), 0), [p(date(2026, 7, 31), 11)])
        assert direct[0].kind == "initial filing" and direct[0].deadline.date() == date(2026, 8, 7)

    def test_amendments(self) -> None:
        series = [
            p(date(2026, 9, 30), 7.5),
            p(date(2026, 10, 31), 11),
            p(date(2026, 11, 30), 16.5),
            p(date(2026, 12, 31), 4),
        ]
        kinds = [
            (o.event_date, o.kind, o.detail) for o in Schedule13G().run("X", "firm", p(date(2026, 6, 30), 6), series)
        ]
        assert kinds[0][2] == "material change at a quarter-end"
        assert kinds[1][2] == "above 10% at a month-end" and kinds[2][2].startswith("moved more than 5%")
        assert kinds[3][2] == "moved more than 5% since the last 10% report; now at or below 5%"
        drop = Schedule13G().run("X", "firm", p(date(2026, 6, 30), 7), [p(date(2026, 9, 30), 4)])
        assert [o.detail for o in drop] == ["no longer above 5% at a quarter-end"]


class Test13D:
    def test_initial_and_material_amendments(self) -> None:
        series = [
            p(date(2026, 10, 5), 5.3),
            p(date(2026, 10, 6), 5.8),
            p(date(2026, 10, 26), 6.4),
            p(date(2026, 10, 27), 4.9),
        ]
        obs = Schedule13D().run("X", "firm", p(date(2026, 10, 2), 4), series)
        assert [(o.kind, o.deadline.date()) for o in obs] == [
            ("initial filing", date(2026, 10, 13)),
            ("amendment", date(2026, 10, 28)),
            ("amendment", date(2026, 10, 29)),
        ]


class TestShortSelling:
    def test_eu_bands_both_ways_and_public_at_half_a_percent(self) -> None:
        days = [date(2026, 8, d) for d in (3, 4, 5, 6)]
        obs = eu_short_selling().run(
            "E",
            "firm",
            p(date(2026, 7, 31), 0.05),
            [p(days[0], 0.12), p(days[1], 0.51), p(days[2], 0.49), p(days[3], 0.05)],
        )
        assert [(o.kind, o.event_date.day) for o in obs] == [
            ("notification", 3),
            ("notification", 4),
            ("public disclosure", 4),
            ("notification", 5),
            ("public disclosure", 5),
            ("notification", 6),
        ]
        assert obs[0].deadline.strftime("%H:%M %Z") == "15:30 CEST"

    def test_uk_regime_change(self) -> None:
        uk = uk_short_selling()
        old = uk.run("U", "firm", p(date(2026, 7, 9), 0.45), [p(date(2026, 7, 10), 0.55)])
        new = uk.run("U", "firm", p(date(2026, 7, 14), 0.45), [p(date(2026, 7, 15), 0.55)])
        assert [o.kind for o in old] == ["notification", "public disclosure"] and old[0].deadline.strftime(
            "%H:%M"
        ) == "15:30"
        assert [o.kind for o in new] == ["notification"] and new[0].deadline.strftime("%d %H:%M") == "16 23:59"
        assert uk.run("U", "firm", p(date(2026, 7, 14), 0.0), [p(date(2026, 7, 15), 0.15)]) == []  # below 0.2%


class TestIndia:
    def test_sast_and_fpi_limit(self) -> None:
        sast = IndiaSast().run(
            "I",
            "IG-1",
            p(date(2026, 7, 14), 4),
            [p(date(2026, 7, 15), 5), p(date(2026, 8, 20), 7.02), p(date(2026, 8, 21), 4.9)],
        )
        assert [o.kind for o in sast] == ["Reg 29(1) disclosure", "Reg 29(2) disclosure", "Reg 29(2) disclosure"]
        assert sast[0].deadline.date() == date(2026, 7, 17)
        fpi = IndiaFpiLimit().run(
            "I", "IG-1", p(date(2026, 8, 7), 9.8), [p(date(2026, 8, 10), 10.06), p(date(2026, 8, 17), 9.8)]
        )
        assert [o.kind for o in fpi] == ["limit breach: divest or reclassify", "breach resolved"]
        assert fpi[0].hard_limit and fpi[0].deadline.date() == date(2026, 8, 18)


def test_cause_attribution() -> None:
    def level(s: int, d: int) -> int:
        return int(s * 100 > 5 * d)

    before = Point(date(2026, 9, 14), 4_900_000, SO)
    assert cause_of(before, Point(date(2026, 9, 15), 4_900_000, 94_000_000), level) == "corporate action"
    assert cause_of(before, Point(date(2026, 9, 15), 5_100_000, SO), level) == "trade"
    assert cause_of(before, Point(date(2026, 9, 15), 4_960_000, 98_000_000), level) == "trade and corporate action"


@pytest.fixture(scope="module")
def monitor(scenario) -> DisclosureMonitor:
    return DisclosureMonitor(scenario.ref, scenario.history, scenario.shares)


def test_storyline_obligations(monitor) -> None:
    truth = monitor.run("truth")
    found = {(o.regime, o.issuer_id, o.kind): o for o in truth.obligations}
    assert found[("US 13G", "US05", "initial filing")].deadline.strftime("%Y-%m-%d %H:%M") == "2026-11-16 22:00"
    assert found[("US 13G", "US29", "initial filing")].cause == "corporate action"
    assert found[("US 13G", "US17", "amendment")].deadline.date() == date(2026, 9, 8)
    assert found[("US 13D", "US23", "initial filing")].deadline.date() == date(2026, 10, 13)
    assert found[("India FPI limit", "IN07", "limit breach: divest or reclassify")].deadline.date() == date(2026, 8, 18)
    assert found[("Position limits", "SWH", "spot month SWH-U26 limit breach")].hard_limit
    assert not [o for o in truth.obligations if o.regime == "UK SSR" and o.public]  # UK02 crossed 0.5% after 13 July
    assert ("US 13G", "US11", "initial filing") not in found  # above 5% only inside the quarter
    assert truth.by_regime()["US 13G"] == 4


def test_vendor_data_and_the_corporate_action_calendar(scenario, monitor) -> None:
    truth = monitor.run("truth")
    raw = DisclosureMonitor(scenario.ref, scenario.history, scenario.shares, MonitorConfig(calendar=False))
    a = score(truth, raw.run("vendor_a"))
    assert {(o.regime, o.issuer_id) for o in a["missed"]} == {("EU SSR", "EU03"), ("US 13G", "US33")}
    dual = raw.run("dual")
    assert len(dual.reviews) == 5 and {r["only_in"] for r in dual.reviews} == {"vendor_b"}
    calendar_dual = monitor.run("dual")
    assert score(truth, calendar_dual) == {"missed": [], "false": []} and len(calendar_dual.reviews) == 1
    assert monitor.data_exceptions()
    with pytest.raises(ValueError):
        monitor.run("vendor_c")


def test_drill_down_and_draft_filing(scenario, monitor) -> None:
    rows = monitor.breakdown("UK02", "firm", date(2026, 7, 20), "net")
    assert rows and all(r["counted_shares"] < 0 for r in rows)
    queue = ApprovalQueue(AuditLog())
    desk = FilingDesk(monitor, queue)
    us29 = next(o for o in monitor.run("reconciled").obligations if o.issuer_id == "US29")
    analyst, officer = Principal("ana", Role.COMPLIANCE_ANALYST), Principal("olu", Role.COMPLIANCE_OFFICER)
    with pytest.raises(PermissionDenied):
        desk.draft(us29, Principal("t", Role.TRADER))
    draft = desk.draft(us29, analyst)
    assert (
        draft.form == "Schedule 13G"
        and draft.fields["percent_of_class"] == "5.16%"
        and "not submitted" in draft.render()
    )
    request = desk.submit(draft.id, analyst, "US29 passive crossing after the buyback")
    with pytest.raises(ApprovalError):
        queue.approve(request.id, analyst)
    queue.approve(request.id, officer)
    assert draft.status.startswith("approved")
    swh = next(o for o in monitor.run("truth").obligations if o.regime == "Position limits")
    short = next(o for o in monitor.run("truth").obligations if o.regime == "UK SSR")
    assert "commodity" in desk.draft(swh, analyst).fields and "net_short_position" in desk.draft(short, analyst).fields


def test_position_limits_aggregate_and_exclude_independent_controllers(scenario) -> None:
    limits = PositionLimits(scenario.ref)
    assert "MCT" not in limits.funds and "MAC" in limits.funds
    u26 = next(i for i in scenario.ref.instruments.values() if i.symbol == "SWH-U26")
    assert limits.spot_month_start(u26) == date(2026, 8, 28)  # the day before the first notice day (31 August)
    d = date(2026, 9, 8)
    assert limits.in_spot_month(u26, d) and not limits.in_spot_month(u26, date(2026, 8, 27))

    def held(fund: str, n: int):
        return lambda f, i: n if (f, i) == (fund, u26.id) else 0

    assert limits.hits(u26, held("MAC", 590), held("MAC", 620), d)[0].hard_limit
    assert limits.hits(u26, held("MCT", 0), held("MCT", 620), d)[0].hard_limit  # counted in the spot month
    assert limits.hits(u26, held("MCT", 0), held("MCT", 2100), date(2026, 8, 3)) == []  # left out before it
    equity = scenario.ref.equity_of("US01")
    assert limits.hits(equity, lambda f, i: 0, lambda f, i: 1, d) == []
