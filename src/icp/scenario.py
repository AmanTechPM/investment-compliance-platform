"""The default synthetic scenario: the firm, its rulebook and lists, and four months of trading history.

The history is generated with the legacy engine as the live pre-trade system, so it contains exactly the trades the
legacy engine let through. Every product then works on that history: the shadow comparison (project 1), the
disclosure monitor (project 2), and the watch list that surveillance uses (project 3).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from functools import cache

from icp.firm.history import History, PositionBook, simulate, trading_days
from icp.firm.market import (
    PriceHistory,
    SharesOutstanding,
    build_shares_outstanding,
    reconciled_shares,
    simulate_prices,
)
from icp.firm.model import CorporateAction, Order, ReferenceData
from icp.firm.reference import (
    END,
    START,
    IssuerSeed,
    Storyline,
    build_reference,
    corporate_actions,
    list_entries,
    storylines,
)
from icp.pretrade.engine import LEGACY, NEW, EngineSettings, HeadroomProvider, PreTradeEngine
from icp.pretrade.lists import ListService, LocateBook
from icp.pretrade.rules import RuleBook

DEFAULT_SEED = 7


@dataclass
class Scenario:
    seed: int
    quick: bool
    ref: ReferenceData
    seeds: dict[str, IssuerSeed]
    prices: PriceHistory
    shares: SharesOutstanding
    corporate_actions: list[CorporateAction]
    lists: ListService
    locates: LocateBook
    rulebook: RuleBook
    storylines: list[Storyline]
    history: History
    headroom: HeadroomProvider | None = None

    def engine(self, settings: EngineSettings = NEW, rulebook: RuleBook | None = None) -> PreTradeEngine:
        return PreTradeEngine(
            self.ref,
            self.prices,
            self.shares,
            rulebook or self.rulebook,
            self.lists,
            self.locates,
            settings=settings,
            headroom=self.headroom,
        )

    def legacy(self) -> PreTradeEngine:
        return self.engine(LEGACY)

    def replay(self) -> Sequence[tuple[Order, PositionBook, list[Order]]]:
        """Every order with the positions and same-day accepted orders the live system saw when it arrived."""
        out = []
        for d, orders in self.history.orders_by_day().items():
            book, working = self.history.book_before(d), []
            for order in orders:
                out.append((order, book, list(working)))
                if self.history.status[order.id] == "filled":
                    working.append(order)
        return out


@cache
def build_scenario(seed: int = DEFAULT_SEED, quick: bool = False) -> Scenario:
    ref, seeds = build_reference(seed)
    days = trading_days(START, END)
    entries = list_entries()
    events = [(e.issuer_id, e.event_date, e.event_direction) for e in entries if e.event_date is not None]
    prices = simulate_prices(ref, seeds, days, seed, events)
    actions = corporate_actions(seeds)
    shares = build_shares_outstanding(ref, seeds, actions)
    lists = ListService(entries)
    locates = LocateBook()
    rulebook = RuleBook.load()
    live = PreTradeEngine(ref, prices, shares, rulebook, lists, locates, settings=LEGACY)

    def decide(order: Order, book: PositionBook, working: Sequence[Order]) -> bool:
        return not live.check(order, book, working).blocking

    def avoided(issuer_id: str, d: date) -> bool:  # traders avoid names on the restricted and grey lists
        return any(lists.active(name, issuer_id, d) is not None for name in ("restricted", "grey"))

    history = simulate(
        ref,
        seeds,
        prices,
        storylines(ref),
        decide,
        restricted_on=avoided,
        golden_shares=lambda issuer_id, d: reconciled_shares(shares, issuer_id, d),
        seed=seed,
        quick=quick,
        on_locate=locates.add,
    )
    scenario = Scenario(
        seed, quick, ref, seeds, prices, shares, actions, lists, locates, rulebook, storylines(ref), history
    )
    from icp.disclosure.headroom import DisclosureHeadroom  # built after the history it reads

    scenario.headroom = DisclosureHeadroom.from_scenario(scenario)
    return scenario
