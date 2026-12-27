"""The pre-trade engine.

``check`` evaluates one order against every rule in force for its fund, on the position the order would leave:
yesterday's closing positions, plus today's open orders, plus the order itself. Each result explains itself with the
numbers behind it. Orders that reduce an exposure are never blocked by the limit they move away from.

``EngineSettings`` switches individual behaviours off. The legacy engine is simulated by switching off everything it
lacks (see ``LEGACY``); the shadow comparison switches them back one at a time to explain each disagreement.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from fractions import Fraction
from typing import Any, Protocol

from icp.core.approvals import ApprovalQueue, ApprovalRequest
from icp.core.entitlements import Principal, Role, can, require
from icp.firm.history import PositionBook
from icp.firm.market import PriceHistory, SharesOutstanding, notional_usd, reconciled_shares, unit_exposure_usd
from icp.firm.measures import long_shares
from icp.firm.model import AssetClass, Instrument, Order, ReferenceData, Side
from icp.pretrade.lists import ListService, LocateBook
from icp.pretrade.rules import SEVERITY_OUTCOME, Outcome, Rule, RuleBook

QtyFn = Callable[[str, str], int]


@dataclass(frozen=True)
class EngineSettings:
    name: str = "new"
    include_open_orders: bool = True
    look_through: bool | frozenset[AssetClass] = True  # True, False, or the asset classes looked through to the issuer
    grey_list: bool = True
    disclosure_checks: bool = True
    position_limits: bool = True
    shares_source: str = "reconciled"  # or "truth", "vendor_a", "vendor_b"
    exact_arithmetic: bool = True
    respect_effective_dates: bool = True


NEW = EngineSettings()
# The legacy engine's behaviour. The last switch is the one nobody documented: it applies rules before their
# effective date. The shadow attribution does not know about it, so its disagreements surface as unexplained.
LEGACY = EngineSettings(
    name="legacy",
    include_open_orders=False,
    look_through=False,
    grey_list=False,
    disclosure_checks=False,
    position_limits=False,
    shares_source="vendor_b",
    exact_arithmetic=False,
    respect_effective_dates=False,
)


@dataclass(frozen=True)
class HeadroomHit:
    regime: str
    hard_limit: bool
    message: str
    values: dict[str, Any] = field(default_factory=dict)


class HeadroomProvider(Protocol):
    def ownership_hits(self, issuer_id: str, fund_id: str, pre: QtyFn, post: QtyFn, d: date) -> list[HeadroomHit]: ...

    def position_limit_hits(self, inst: Instrument, pre: QtyFn, post: QtyFn, d: date) -> list[HeadroomHit]: ...


@dataclass(frozen=True)
class RuleResult:
    rule_id: str
    rule_type: str
    outcome: Outcome
    message: str
    trader_message: str
    source: str
    values: dict[str, Any] = field(default_factory=dict)
    overridable: bool = False
    overridden: bool = False


@dataclass
class Decision:
    order_id: str
    outcome: Outcome
    results: list[RuleResult]
    rules_evaluated: int
    engine: str

    @property
    def blocking(self) -> bool:
        """Blocked, or held for review: either way the order does not reach the market now."""
        return self.outcome >= Outcome.REVIEW

    def rule_ids(self, at_least: Outcome = Outcome.WARN) -> list[str]:
        return [r.rule_id for r in self.results if r.outcome >= at_least]

    def view(self, principal: Principal) -> dict[str, Any]:
        """What a principal may see. Front-office users never learn that an issuer is on the grey list."""
        full = can(principal, "pretrade.explain.full")
        shown = [r for r in self.results if r.outcome > Outcome.PASS or r.overridden]
        return {
            "order_id": self.order_id,
            "outcome": self.outcome.label,
            "results": [
                {
                    "rule": r.rule_id if full or r.rule_type != "grey_list" else None,
                    "outcome": "overridden" if r.overridden else r.outcome.label,
                    "message": r.message if full else r.trader_message,
                    **({"source": r.source, "values": r.values} if full else {}),
                }
                for r in shown
            ],
        }


def exceeds(value: float, base: float, limit_pct: float, exact: bool) -> bool:
    """Is ``value / base`` above ``limit_pct`` percent? The legacy rounded to two decimals before comparing."""
    if base <= 0:
        return value > 0
    if exact:
        return value * 100 > limit_pct * base
    return round(value / base * 100, 2) > limit_pct


class PreTradeEngine:
    def __init__(
        self,
        ref: ReferenceData,
        prices: PriceHistory,
        shares: SharesOutstanding,
        rulebook: RuleBook,
        lists: ListService,
        locates: LocateBook,
        *,
        settings: EngineSettings = NEW,
        headroom: HeadroomProvider | None = None,
        overrides: OverrideBook | None = None,
    ) -> None:
        rulebook.validate_funds(set(ref.funds))
        self.ref, self.prices, self.shares = ref, prices, shares
        self.rulebook, self.lists, self.locates = rulebook, lists, locates
        self.settings, self.headroom = settings, headroom
        self.overrides = overrides or OverrideBook()
        self._units: dict[tuple[str, date], float] = {}
        self._evaluators: dict[str, Callable[[_Context, Rule], RuleResult | None]] = {
            "restricted_list": self._restricted,
            "grey_list": self._grey,
            "issuer_concentration": self._issuer_concentration,
            "aggregate_concentration": self._aggregate_concentration,
            "ownership_limit": self._ownership,
            "country_cap": lambda c, r: self._group_cap(c, r, "country"),
            "sector_cap": lambda c, r: self._group_cap(c, r, "sector"),
            "prohibited_asset_class": self._prohibited,
            "short_locate": self._locate,
            "max_order_notional": self._notional,
            "disclosure_headroom": self._disclosure,
            "position_limit": self._position_limit,
        }

    # ------------------------------------------------------------------ public API
    def check(self, order: Order, book: PositionBook, working: Sequence[Order] = ()) -> Decision:
        ctx = _Context(self, order, book, working)
        results: list[RuleResult] = []
        rules = self.rulebook.applicable(order.fund_id, order.trade_date, self.settings.respect_effective_dates)
        for rule in rules:
            result = self._evaluators[rule.type](ctx, rule)
            if result is None:
                continue
            if rule.overridable and self.overrides.has(order.id, rule.id):
                result = replace(result, outcome=Outcome.PASS, overridden=True)
            results.append(result)
        outcome = max((r.outcome for r in results), default=Outcome.PASS)
        return Decision(order.id, outcome, results, len(rules), self.settings.name)

    def with_settings(self, settings: EngineSettings) -> PreTradeEngine:
        return PreTradeEngine(
            self.ref,
            self.prices,
            self.shares,
            self.rulebook,
            self.lists,
            self.locates,
            settings=settings,
            headroom=self.headroom,
            overrides=self.overrides,
        )

    def with_rulebook(self, rulebook: RuleBook) -> PreTradeEngine:
        return PreTradeEngine(
            self.ref,
            self.prices,
            self.shares,
            rulebook,
            self.lists,
            self.locates,
            settings=self.settings,
            headroom=self.headroom,
            overrides=self.overrides,
        )

    # ------------------------------------------------------------------ helpers
    def sees_through(self, asset_class: AssetClass) -> bool:
        lt = self.settings.look_through
        return asset_class is AssetClass.EQUITY or lt is True or (not isinstance(lt, bool) and asset_class in lt)

    def issuer_of(self, inst: Instrument) -> str | None:
        if inst.issuer_id is None:
            return None
        return inst.issuer_id if self.sees_through(inst.asset_class) else None

    def issuer_instruments(self, issuer_id: str) -> list[Instrument]:
        return [i for i in self.ref.instruments_of(issuer_id) if self.sees_through(i.asset_class)]

    def unit(self, inst_id: str, d: date) -> float:
        key = (inst_id, d)
        if key not in self._units:
            self._units[key] = unit_exposure_usd(self.ref.instruments[inst_id], self.prices, d, self.ref)
        return self._units[key]

    def shares_outstanding(self, issuer_id: str, d: date) -> int:
        if self.settings.shares_source == "reconciled":
            return reconciled_shares(self.shares, issuer_id, d)
        return self.shares.value(issuer_id, d, self.settings.shares_source)

    @staticmethod
    def _result(
        rule: Rule, outcome: Outcome | None, message: str, trader_message: str | None = None, **values: Any
    ) -> RuleResult:
        return RuleResult(
            rule.id,
            rule.type,
            outcome if outcome is not None else SEVERITY_OUTCOME[rule.severity],
            message,
            trader_message if trader_message is not None else message,
            rule.source,
            values,
            rule.overridable,
        )

    # ------------------------------------------------------------------ evaluators
    def _restricted(self, ctx: _Context, rule: Rule) -> RuleResult | None:
        if ctx.issuer_id is None:
            return None
        entry = self.lists.active("restricted", ctx.issuer_id, ctx.d, ctx.order.fund_id)
        if entry is None:
            return None
        name = self.ref.issuers[ctx.issuer_id].name
        via = (
            ""
            if ctx.inst.asset_class is AssetClass.EQUITY
            else f" (via {ctx.inst.asset_class.value} {ctx.inst.symbol})"
        )
        return self._result(
            rule,
            None,
            f"{name} is on the restricted list since {entry.added} ({entry.id}){via}",
            f"Blocked: {name} is on the restricted list",
            entry=entry.id,
            asset_class=ctx.inst.asset_class.value,
        )

    def _grey(self, ctx: _Context, rule: Rule) -> RuleResult | None:
        if not self.settings.grey_list or ctx.issuer_id is None:
            return None
        entry = self.lists.active("grey", ctx.issuer_id, ctx.d, ctx.order.fund_id)
        if entry is None:
            return None
        name = self.ref.issuers[ctx.issuer_id].name
        return self._result(
            rule,
            None,
            f"{name} is on the grey list ({entry.id}): held for compliance review",
            "Held for compliance review",
            entry=entry.id,
        )

    def _issuer_concentration(self, ctx: _Context, rule: Rule) -> RuleResult | None:
        if ctx.issuer_id is None:
            return None
        fund, nav = ctx.order.fund_id, ctx.fund_nav
        pre = ctx.issuer_exposure(fund, ctx.issuer_id, with_open=False, with_order=False)
        before = ctx.issuer_exposure(fund, ctx.issuer_id, with_order=False)
        post = ctx.issuer_exposure(fund, ctx.issuer_id)
        limit = rule.params["max_pct_nav"]
        if post <= before or not exceeds(post, nav, limit, self.settings.exact_arithmetic):
            return None
        name = self.ref.issuers[ctx.issuer_id].name
        return self._result(
            rule,
            None,
            f"Exposure to {name} would be {post / nav:.3%} of {fund} NAV, above the {limit:g}% limit "
            f"(positions {pre / nav:.3%}, open orders {(before - pre) / nav:+.3%}, this order {(post - before) / nav:+.3%})",
            post_pct=round(post / nav * 100, 4),
            limit_pct=limit,
            positions_pct=round(pre / nav * 100, 4),
            open_orders_pct=round((before - pre) / nav * 100, 4),
            order_pct=round((post - before) / nav * 100, 4),
        )

    def _aggregate_concentration(self, ctx: _Context, rule: Rule) -> RuleResult | None:
        if ctx.issuer_id is None:
            return None
        nav, threshold, cap = ctx.fund_nav, rule.params["threshold_pct_nav"], rule.params["max_aggregate_pct_nav"]
        exact = self.settings.exact_arithmetic

        def aggregate(with_order: bool) -> tuple[float, int]:
            big = [v for v in ctx.fund_exposures(with_order=with_order).values() if exceeds(v, nav, threshold, exact)]
            return sum(big), len(big)

        post, count = aggregate(True)
        before, _ = aggregate(False)
        if post <= before or not exceeds(post, nav, cap, exact):
            return None
        return self._result(
            rule,
            None,
            f"Holdings above {threshold:g}% of NAV would total {post / nav:.2%} of {ctx.order.fund_id} NAV across "
            f"{count} issuers, above the {cap:g}% cap",
            aggregate_pct=round(post / nav * 100, 4),
            issuers_above_threshold=count,
            cap_pct=cap,
        )

    def _ownership(self, ctx: _Context, rule: Rule) -> RuleResult | None:
        if ctx.issuer_id is None:
            return None
        insts = self.issuer_instruments(ctx.issuer_id)

        def held(with_order: bool) -> int:
            return sum(long_shares(ctx.qty(f, i.id, with_order=with_order), i) for f in self.ref.funds for i in insts)

        post, before = held(True), held(False)
        if post <= before:
            return None
        so, limit = self.shares_outstanding(ctx.issuer_id, ctx.d), rule.params["max_pct_outstanding"]
        if self.settings.exact_arithmetic:
            breach = Fraction(post * 100, so) > Fraction(str(limit))
        else:
            breach = round(post / so * 100, 2) > limit
        if not breach:
            return None
        name = self.ref.issuers[ctx.issuer_id].name
        return self._result(
            rule,
            None,
            f"Firm-wide ownership of {name} would be {post / so:.3%} of {so:,} shares outstanding "
            f"({self.settings.shares_source}), above the {limit:g}% limit",
            post_shares=post,
            shares_outstanding=so,
            post_pct=round(post / so * 100, 4),
            limit_pct=limit,
        )

    def _group_cap(self, ctx: _Context, rule: Rule, attribute: str) -> RuleResult | None:
        if ctx.issuer_id is None:
            return None
        group = getattr(self.ref.issuers[ctx.issuer_id], attribute)
        if group in rule.params.get("exclude", ()):
            return None
        nav, limit = ctx.fund_nav, rule.params["max_pct_nav"]

        def total(with_order: bool) -> float:
            exposures = ctx.fund_exposures(with_order=with_order)
            return sum(v for i, v in exposures.items() if getattr(self.ref.issuers[i], attribute) == group)

        post, before = total(True), total(False)
        if post <= before or not exceeds(post, nav, limit, self.settings.exact_arithmetic):
            return None
        return self._result(
            rule,
            None,
            f"{attribute.title()} exposure to {group} would be {post / nav:.2%} of NAV, above the {limit:g}% cap",
            group=group,
            post_pct=round(post / nav * 100, 4),
        )

    def _prohibited(self, ctx: _Context, rule: Rule) -> RuleResult | None:
        if ctx.inst.asset_class.value not in rule.params["asset_classes"]:
            return None
        before = ctx.qty(ctx.order.fund_id, ctx.inst.id, with_order=False)
        if abs(before + ctx.order.signed_quantity) < abs(before):
            return None  # closing out a prohibited position is allowed
        return self._result(
            rule,
            None,
            f"{ctx.order.fund_id} may not trade {ctx.inst.asset_class.value} instruments",
            asset_class=ctx.inst.asset_class.value,
        )

    def _locate(self, ctx: _Context, rule: Rule) -> RuleResult | None:
        if ctx.order.side is not Side.SHORT:
            return None
        located = self.locates.located(ctx.order.fund_id, ctx.inst.id, ctx.d)
        used = ctx.open_shorts(ctx.order.fund_id, ctx.inst.id)
        if located - used >= ctx.order.quantity:
            return None
        return self._result(
            rule,
            None,
            f"Short sale of {ctx.order.quantity:,} needs a locate: {located:,} located today, {used:,} already used",
            located=located,
            used=used,
        )

    def _notional(self, ctx: _Context, rule: Rule) -> RuleResult | None:
        value = notional_usd(ctx.inst, ctx.order.quantity, self.prices, ctx.d)
        if value <= rule.params["max_usd"]:
            return None
        return self._result(
            rule,
            None,
            f"Order notional ${value:,.0f} is above the ${rule.params['max_usd']:,.0f} single-order limit",
            notional_usd=round(value),
        )

    def _disclosure(self, ctx: _Context, rule: Rule) -> RuleResult | None:
        if not self.settings.disclosure_checks or self.headroom is None or ctx.issuer_id is None:
            return None
        hits = self.headroom.ownership_hits(ctx.issuer_id, ctx.order.fund_id, ctx.pre_fn, ctx.post_fn, ctx.d)
        return self._hits(rule, hits)

    def _position_limit(self, ctx: _Context, rule: Rule) -> RuleResult | None:
        if not self.settings.position_limits or self.headroom is None or ctx.inst.asset_class is not AssetClass.FUTURE:
            return None
        return self._hits(rule, self.headroom.position_limit_hits(ctx.inst, ctx.pre_fn, ctx.post_fn, ctx.d))

    def _hits(self, rule: Rule, hits: list[HeadroomHit]) -> RuleResult | None:
        if not hits:
            return None
        hard = any(h.hard_limit for h in hits)
        outcome = SEVERITY_OUTCOME[rule.severity] if hard else Outcome.WARN
        return self._result(
            rule, outcome, "; ".join(h.message for h in hits), regimes=[h.regime for h in hits], hard_limit=hard
        )


class _Context:
    """Quantities for one check: closing positions, plus open orders (if counted), plus the order."""

    def __init__(self, engine: PreTradeEngine, order: Order, book: PositionBook, working: Sequence[Order]) -> None:
        self.engine, self.order, self.book, self.d = engine, order, book, order.trade_date
        self.inst = engine.ref.instruments[order.instrument_id]
        self.fund_nav = engine.ref.funds[order.fund_id].nav_usd
        self.issuer_id = engine.issuer_of(self.inst)
        self.open: dict[tuple[str, str], int] = defaultdict(int)
        self.shorts: dict[tuple[str, str], int] = defaultdict(int)
        if engine.settings.include_open_orders:
            for w in working:
                self.open[(w.fund_id, w.instrument_id)] += w.signed_quantity
                if w.side is Side.SHORT:
                    self.shorts[(w.fund_id, w.instrument_id)] += w.quantity
        self._exposures: dict[bool, dict[str, float]] = {}

    def qty(self, fund_id: str, inst_id: str, *, with_open: bool = True, with_order: bool = True) -> int:
        q = self.book.qty(fund_id, inst_id)
        if with_open:
            q += self.open.get((fund_id, inst_id), 0)
        if with_order and fund_id == self.order.fund_id and inst_id == self.order.instrument_id:
            q += self.order.signed_quantity
        return q

    def pre_fn(self, fund_id: str, inst_id: str) -> int:
        """Before this order: positions plus open orders (if counted), so an order is judged on its own effect."""
        return self.qty(fund_id, inst_id, with_order=False)

    def post_fn(self, fund_id: str, inst_id: str) -> int:
        return self.qty(fund_id, inst_id)

    def open_shorts(self, fund_id: str, inst_id: str) -> int:
        return self.shorts.get((fund_id, inst_id), 0)

    def issuer_exposure(
        self, fund_id: str, issuer_id: str, *, with_open: bool = True, with_order: bool = True
    ) -> float:
        return sum(
            abs(self.qty(fund_id, i.id, with_open=with_open, with_order=with_order)) * self.engine.unit(i.id, self.d)
            for i in self.engine.issuer_instruments(issuer_id)
        )

    def fund_exposures(self, *, with_order: bool = True) -> dict[str, float]:
        """Gross exposure per issuer for the order's fund (cached per check)."""
        if with_order in self._exposures:
            return self._exposures[with_order]
        fund = self.order.fund_id
        inst_ids = set(self.book.fund_positions(fund)) | {i for (f, i) in self.open if f == fund}
        inst_ids.add(self.order.instrument_id)
        out: dict[str, float] = defaultdict(float)
        for inst_id in inst_ids:
            issuer = self.engine.issuer_of(self.engine.ref.instruments[inst_id])
            if issuer is not None:
                out[issuer] += abs(self.qty(fund, inst_id, with_order=with_order)) * self.engine.unit(inst_id, self.d)
        self._exposures[with_order] = dict(out)
        return self._exposures[with_order]


class OverrideError(Exception):
    pass


class OverrideBook:
    """Approved overrides, per order and rule. Only rules marked ``overridable`` honour them."""

    def __init__(self) -> None:
        self._approved: set[tuple[str, str]] = set()

    def has(self, order_id: str, rule_id: str) -> bool:
        return (order_id, rule_id) in self._approved

    def register(self, queue: ApprovalQueue) -> None:
        queue.on_approved("pretrade.override", lambda p: self._approved.add((p["order_id"], p["rule_id"])))

    def request(
        self, queue: ApprovalQueue, maker: Principal, decision: Decision, rule_id: str, reason: str
    ) -> ApprovalRequest:
        require(maker, "pretrade.override.request")
        result = next((r for r in decision.results if r.rule_id == rule_id), None)
        if result is None or result.outcome is not Outcome.BLOCK:
            raise OverrideError(f"{rule_id} did not block order {decision.order_id}")
        if not result.overridable:
            raise OverrideError(f"{rule_id} is a hard limit and cannot be overridden")
        payload = {"order_id": decision.order_id, "rule_id": rule_id, "message": result.message}
        return queue.submit(
            "pretrade.override", payload, maker, reason, approver_roles=frozenset({Role.COMPLIANCE_OFFICER})
        )
