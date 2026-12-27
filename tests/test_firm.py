from __future__ import annotations

from collections import Counter
from datetime import date

from icp.core.ids import is_valid_isin
from icp.firm.market import EVENT_MOVE, reconciled_shares
from icp.firm.measures import long_shares, net_shares
from icp.firm.model import AssetClass, Side
from icp.firm.reference import build_reference
from icp.scenario import build_scenario


def test_reference_is_deterministic_and_synthetic() -> None:
    a, _ = build_reference(7)
    b, _ = build_reference(7)
    assert [i.name for i in a.issuers.values()] == [i.name for i in b.issuers.values()]
    assert Counter(i.market.value for i in a.issuers.values()) == {"US": 60, "UK": 12, "EU": 16, "IN": 12}
    assert all(i.domain.endswith(".example") for i in a.issuers.values())
    assert all(is_valid_isin(i.id) for i in a.instruments.values() if i.asset_class is not AssetClass.FUTURE)
    assert all(i.id.startswith("ZZ") for i in a.instruments.values() if i.asset_class is not AssetClass.FUTURE)
    assert a.investor_groups() == {"IG-1": ["IN1", "IN2"]}


def test_scenario_shape(scenario) -> None:
    assert len(scenario.ref.issuers) == 100 and len(scenario.history.days) == 86
    assert len(scenario.history.orders) == 9935
    assert Counter(scenario.history.status.values()) == {"filled": 9910, "rejected": 25}
    assert build_scenario() is scenario  # cached


def test_history_positions_are_the_sum_of_fills(scenario) -> None:
    h = scenario.history
    book = dict(h.initial)
    for order in h.orders:
        if h.status[order.id] == "filled":
            key = (order.fund_id, order.instrument_id)
            book[key] = book.get(key, 0) + order.signed_quantity
    assert {k: v for k, v in book.items() if v} == {k: v for k, v in h.positions_on(h.days[-1]).items() if v}
    assert h.book_before(h.days[0]).snapshot() == {k: v for k, v in h.initial.items() if v}


def test_vendor_feeds_and_reconciliation(scenario) -> None:
    shares = scenario.shares
    effective = date(2026, 9, 15)  # US29 buyback
    truth_before, truth_after = shares.value("US29", date(2026, 9, 14)), shares.value("US29", effective)
    assert truth_after < truth_before
    assert shares.value("US29", effective, "vendor_a") == truth_before  # one day behind
    assert shares.calendar_adjusted("US29", effective, "vendor_a") == truth_after
    assert shares.value("US33", date(2026, 9, 30), "vendor_a") == 10 * shares.value("US33", date(2026, 9, 30))
    assert shares.value("US36", date(2026, 9, 30), "vendor_b") > shares.value("US36", date(2026, 9, 30))
    assert reconciled_shares(shares, "US33", date(2026, 9, 30)) == shares.value("US33", date(2026, 9, 30))
    assert reconciled_shares(shares, "US29", effective, calendar=False) == truth_before
    assert reconciled_shares(shares, "US29", effective) == truth_after
    assert [d for d, _ in shares.changes("EU03")][-1] == date(2026, 8, 24)


def test_watch_list_events_move_prices(scenario) -> None:
    inst = scenario.ref.equity_of("US26").id  # WL-1: negative event on 18 September
    before, on = scenario.prices.close(inst, date(2026, 9, 17)), scenario.prices.close(inst, date(2026, 9, 18))
    assert on / before < 1 - EVENT_MOVE / 2


def test_share_equivalents(scenario) -> None:
    ref = scenario.ref
    adr = next(i for i in ref.instruments.values() if i.asset_class is AssetClass.ADR)
    cds = next(i for i in ref.instruments.values() if i.asset_class is AssetClass.CDS)
    option = next(i for i in ref.instruments.values() if i.asset_class is AssetClass.OPTION and i.option_type == "put")
    assert long_shares(10, adr) == 10 * adr.shares_per_unit and long_shares(-10, adr) == 0
    assert long_shares(1_000_000, cds) == 0 and net_shares(1_000_000, cds) == 0
    assert net_shares(10, option) < 0  # a long put is a short delta
    assert Side.SHORT.value == "short"
