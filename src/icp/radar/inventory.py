"""What the radar compares a publication with: the firm's regulatory profile, its control inventory, and requirement
tests that exercise the platform's own code.

The profile says where the firm is regulated and what it does there, as topics. The inventory lists every control the
platform runs (pre-trade rules, disclosure regimes, reports, detectors, the surveillance harness and the personal
trading controls) with the topics each one covers, and is built from the platform itself so it cannot drift from
it. Topics owned outside compliance technology (settlement, technology risk) are routed to their owners.

A requirement test turns a change into something the platform can fail: run the 13G regime on a holding that crosses
5% at a quarter-end and check the deadline, ask the pre-clearance policy for its holding period on the day the new
one starts, and so on. A change is "ready" only when its tests pass against the code that runs, not when someone
ticks a box. ``Platform`` holds the parts a test can exercise, so a proposed change can be tested before approval.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from icp.core.calendars import UK_MARKET
from icp.disclosure.regimes import (
    IndiaFpiLimit,
    IndiaSast,
    Point,
    Regime,
    Schedule13D,
    Schedule13G,
    eu_short_selling,
    uk_short_selling,
)
from icp.pa.preclearance import DEFAULT_POLICY, Policy
from icp.pretrade.rules import Rule, RuleBook
from icp.reporting.identifiers import InstrumentReference
from icp.reporting.thirteenf import reported_value
from icp.surveillance import harness
from icp.surveillance.detectors import DESCRIPTIONS, PRIMARY, Calibration, calibration

Cover = tuple[str, str]  # (jurisdiction, or "*" for any; topic)


@dataclass(frozen=True)
class Entity:
    name: str
    jurisdiction: str
    supervision: str
    exposures: tuple[str, ...]


PROFILE = (
    Entity(
        "Example Capital Management LP",
        "US",
        "SEC-registered investment adviser and Form 13F filer",
        (
            "beneficial-ownership",
            "short-position-reporting",
            "13f",
            "short-sale-locates",
            "position-limits",
            "settlement",
            "front-running",
            "insider-dealing",
            "surveillance-testing",
            "pre-clearance",
            "holding-period",
            "code-of-ethics-reporting",
        ),
    ),
    Entity(
        "Example Capital (UK) LLP",
        "UK",
        "FCA investment firm trading UK and EU shares",
        (
            "short-selling",
            "short-sale-locates",
            "transaction-reporting",
            "settlement",
            "front-running",
            "surveillance-testing",
        ),
    ),
    Entity(
        "Example European Opportunities ICAV",
        "EU",
        "UCITS with an Irish management company, supervised by the Central Bank of Ireland",
        ("short-selling", "short-sale-locates", "ucits-diversification", "operational-resilience", "settlement"),
    ),
    Entity(
        "Example India funds IN1 and IN2",
        "IN",
        "foreign portfolio investors registered with SEBI, in one investor group",
        ("takeover-disclosure", "foreign-investment-limits"),
    ),
    Entity(
        "Firm-wide policies",
        "firm",
        "the firm's risk, surveillance and code-of-ethics committees",
        ("ownership-limits", "holding-period", "front-running", "pre-clearance"),
    ),
)
NOT_EXPOSED = {"treasury-clearing": "the firm does not trade US Treasury securities or Treasury repo"}
ROUTES = {
    "settlement": "Operations (settlement)",
    "treasury-clearing": "Operations (settlement)",
    "operational-resilience": "Technology risk",
}


def exposure(profile: tuple[Entity, ...] = PROFILE) -> dict[str, frozenset[str]]:
    return {e.jurisdiction: frozenset(e.exposures) for e in profile}


# ------------------------------------------------------------------------------------------------ inventory
@dataclass(frozen=True)
class Control:
    id: str
    title: str
    product: str
    covers: tuple[Cover, ...]

    def covers_topic(self, jurisdiction: str, topic: str) -> bool:
        return any(t == topic and j in ("*", jurisdiction) for j, t in self.covers)


RULE_TYPE_COVERS: dict[str, tuple[Cover, ...]] = {
    "restricted_list": (("*", "restricted-list"),),
    "grey_list": (("*", "information-barriers"),),
    "ownership_limit": (("firm", "ownership-limits"),),
    "max_order_notional": (("*", "trading-controls"),),
    "short_locate": (("US", "short-sale-locates"), ("UK", "short-sale-locates"), ("EU", "short-sale-locates")),
    "disclosure_headroom": (
        ("US", "beneficial-ownership"),
        ("UK", "short-selling"),
        ("EU", "short-selling"),
        ("IN", "takeover-disclosure"),
        ("IN", "foreign-investment-limits"),
    ),
    "position_limit": (("US", "position-limits"),),
}
REGIMES: tuple[Regime, ...] = (
    Schedule13G(),
    Schedule13D(),
    eu_short_selling(),
    uk_short_selling(),
    IndiaSast(),
    IndiaFpiLimit(),
)
REGIME_CONTROLS: dict[str, tuple[str, tuple[Cover, ...]]] = {
    "US 13G": ("Schedule 13G filings for a qualified institutional investor", (("US", "beneficial-ownership"),)),
    "US 13D": ("Schedule 13D filings for holdings with control intent", (("US", "beneficial-ownership"),)),
    "EU SSR": ("EU net short position notifications and disclosures", (("EU", "short-selling"),)),
    "UK SSR": ("UK net short position notifications", (("UK", "short-selling"),)),
    "India SAST": ("SEBI takeover code disclosures (Regulation 29)", (("IN", "takeover-disclosure"),)),
    "India FPI limit": ("India foreign portfolio investor limit", (("IN", "foreign-investment-limits"),)),
}
DETECTOR_TOPICS = {
    "spoofing": "spoofing",
    "wash": "wash-trades",
    "marking_close": "marking-the-close",
    "front_running": "front-running",
    "trading_ahead": "insider-dealing",
    "crosses": "cross-trades",
}
OTHER_CONTROLS = (
    Control(
        "harness:surveillance",
        "Surveillance testing: threshold sweeps, below-the-line samples, data completeness, outage replays",
        "Trade surveillance",
        (("*", "surveillance-testing"),),
    ),
    Control(
        "limits:position-limits",
        "Futures position limits on aggregated accounts",
        "Disclosure monitor",
        (("US", "position-limits"),),
    ),
    Control(
        "report:uk-transactions", "UK transaction reports", "Regulatory reporting", (("UK", "transaction-reporting"),)
    ),
    Control("report:13f", "Form 13F holdings report", "Regulatory reporting", (("US", "13f"),)),
    Control("pa:preclearance", "Pre-clearance of personal trades", "Personal trading", (("*", "pre-clearance"),)),
    Control(
        "pa:holding-period",
        "Minimum holding period for personal trades",
        "Personal trading",
        (("firm", "holding-period"), ("US", "holding-period")),
    ),
    Control(
        "pa:post-trade",
        "Review of broker feeds against approvals",
        "Personal trading",
        (("*", "personal-trading-review"),),
    ),
    Control(
        "pa:attestations",
        "Quarterly transaction and annual holdings reports",
        "Personal trading",
        (("US", "code-of-ethics-reporting"),),
    ),
)


def regime_control_id(name: str) -> str:
    return "regime:" + name.lower().replace(" ", "-")


def _rule_covers(rule: Rule) -> tuple[Cover, ...]:
    if rule.funds:  # a fund's own limits: UCITS diversification rules are regulatory, the rest are mandate terms
        return (("EU", "ucits-diversification"),) if "UCITS" in rule.id else (("*", "fund-mandates"),)
    return RULE_TYPE_COVERS.get(rule.type, (("*", "fund-mandates"),))


# --------------------------------------------------------------------------------------- requirement tests
@dataclass(frozen=True)
class Platform:
    rulebook: RuleBook
    surveillance: Calibration
    pa_policy: Policy

    @classmethod
    def current(cls) -> Platform:
        return cls(RuleBook.load(), calibration(), DEFAULT_POLICY)


def inventory(platform: Platform) -> dict[str, Control]:
    controls = [Control(f"rule:{r.id}", r.name, "Pre-trade compliance", _rule_covers(r)) for r in platform.rulebook]
    controls += [
        Control(regime_control_id(r.name), REGIME_CONTROLS[r.name][0], "Disclosure monitor", REGIME_CONTROLS[r.name][1])
        for r in REGIMES
    ]
    controls += [
        Control(f"detector:{d}", DESCRIPTIONS.get(d, d), "Trade surveillance", (("*", DETECTOR_TOPICS.get(d, d)),))
        for d in platform.surveillance
    ]
    controls += OTHER_CONTROLS
    return {c.id: c for c in controls}


Check = tuple[bool, str]


@dataclass(frozen=True)
class Requirement:
    thread: str
    control: str
    text: str
    check: Callable[[Platform], Check]


def _when(ts: datetime) -> str:
    return f"{ts:%d %b %Y %H:%M} {ts.tzname()}"


def _schedule_13g(_: Platform) -> Check:
    obligations = Schedule13G().run(
        "PROBE", "firm", Point(date(2026, 8, 31), 400, 10_000), [Point(date(2026, 9, 30), 600, 10_000)]
    )
    due = obligations[0].deadline if obligations else None
    ok = due is not None and due.date() == date(2026, 11, 16)
    return ok, f"6% at the 30 Sep 2026 quarter-end: initial filing due {_when(due) if due else 'never'}"


def _schedule_13d(_: Platform) -> Check:
    obligations = Schedule13D().run(
        "PROBE", "firm", Point(date(2026, 9, 1), 400, 10_000), [Point(date(2026, 9, 2), 600, 10_000)]
    )
    due = obligations[0].deadline if obligations else None
    ok = due is not None and due.date() == date(2026, 9, 10)  # five business days, skipping Labor Day
    return ok, f"crossed 5% on 2 Sep 2026: initial filing due {_when(due) if due else 'never'}"


def _uk_short_selling(_: Platform) -> Check:
    regime = uk_short_selling()

    def on(day: date) -> tuple[datetime | None, bool]:
        obligations = regime.run("PROBE", "firm", Point(day - timedelta(days=1), 0, 10_000), [Point(day, 60, 10_000)])
        notice = next((o.deadline for o in obligations if o.kind == "notification"), None)
        return notice, any(o.public for o in obligations)

    (old_due, old_public), (new_due, new_public) = on(date(2026, 7, 10)), on(date(2026, 7, 13))
    ok = (
        old_public
        and not new_public
        and old_due == UK_MARKET.at(date(2026, 7, 13), 15, 30)
        and new_due == UK_MARKET.at(date(2026, 7, 14), 23, 59)
    )
    describe = {True: "published", False: "not published"}
    return ok, (
        f"0.6% net short on 10 Jul 2026: notify by {_when(old_due) if old_due else 'never'}, {describe[old_public]}; "
        f"on 13 Jul 2026: notify by {_when(new_due) if new_due else 'never'}, {describe[new_public]}"
    )


def _front_running_testing(p: Platform) -> Check:
    tools = ("sweep", "below_the_line", "completeness", "outage_experiments")
    ok = "front_running" in PRIMARY and "front_running" in p.surveillance and all(hasattr(harness, t) for t in tools)
    return (
        ok,
        "the harness sweeps the front-running threshold, samples alerts just below it, finds data gaps and replays outages",
    )


def _calibration_testing(p: Platform) -> Check:
    untested = sorted(set(p.surveillance) - set(PRIMARY))
    ok = not untested
    detail = f"all {len(p.surveillance)} detectors" if ok else f"not {', '.join(untested)}"
    return ok, f"the harness sweeps and samples below the main threshold of {detail}"


def _thirteenf_values(_: Platform) -> Check:
    value = reported_value(1_234, 10.555)
    return value == 13_025, f"1,234 shares at $10.555 are reported as ${value:,}"


def _uk_transaction_scope(_: Platform) -> Check:
    reference = InstrumentReference({"PROBE-EU-ONLY": frozenset({"EU"}), "PROBE-UK": frozenset({"UK"})})
    eu_only = reference.reportable("PROBE-EU-ONLY", date(2028, 4, 3))
    uk = reference.reportable("PROBE-UK", date(2028, 4, 3))
    state = "still reportable" if eu_only else "out of scope"
    return (uk and not eu_only), f"on 3 Apr 2028 a share traded only on EU venues is {state}"


def _ownership_limit(p: Platform) -> Check:
    day = date(2027, 2, 1)
    limits = [
        float(r.params["max_pct_outstanding"])
        for r in p.rulebook
        if r.type == "ownership_limit" and not r.funds and r.in_force(day)
    ]
    binding = min(limits) if limits else None
    return binding is not None and binding <= 12.0, f"firm-wide ownership limit in force on 1 Feb 2027: {binding}%"


def _holding_period(p: Platform) -> Check:
    before, after = p.pa_policy.holding_period(date(2027, 1, 14)), p.pa_policy.holding_period(date(2027, 1, 15))
    return after >= 60, f"holding period {before} days on 14 Jan 2027 and {after} days from 15 Jan 2027"


def _front_running_lookback(p: Platform) -> Check:
    params = p.surveillance.get("front_running", {})
    days = params.get("lookback_trading_days", 0)
    if days >= 1:
        return True, f"the front-running detector looks back {days:g} trading day(s)"
    return False, (
        f"the front-running detector looks back {params.get('max_minutes_ahead', 0):g} minutes and has no "
        "trading-day look-back: this needs a code change, not a new threshold"
    )


REQUIREMENTS = (
    Requirement(
        "R01",
        "regime:us-13g",
        "An initial Schedule 13G is due 45 days after the quarter-end at which holdings are above 5%",
        _schedule_13g,
    ),
    Requirement(
        "R01", "regime:us-13d", "An initial Schedule 13D is due within five business days of crossing 5%", _schedule_13d
    ),
    Requirement(
        "R06",
        "regime:uk-ssr",
        "From 13 July 2026, notify by 23:59 on the next trading day and stop individual public disclosure",
        _uk_short_selling,
    ),
    Requirement(
        "R07",
        "harness:surveillance",
        "Front-running surveillance can be tested for calibration, near misses, data completeness and outages",
        _front_running_testing,
    ),
    Requirement(
        "R08", "harness:surveillance", "Every detector's alert calibration can be tested", _calibration_testing
    ),
    Requirement("R09", "report:13f", "Form 13F values are reported to the nearest dollar", _thirteenf_values),
    Requirement(
        "R10",
        "report:uk-transactions",
        "From 3 April 2028, instruments traded only on EU venues are out of scope",
        _uk_transaction_scope,
    ),
    Requirement(
        "S01",
        "rule:FIRM-OWN-14.9",
        "From 1 February 2027, firm-wide ownership stays at or below 12% of shares outstanding",
        _ownership_limit,
    ),
    Requirement(
        "S02",
        "pa:holding-period",
        "From 15 January 2027, personal trades are held for at least 60 days",
        _holding_period,
    ),
    Requirement(
        "S03",
        "detector:front_running",
        "From 4 January 2027, front-running surveillance looks back to the previous trading day",
        _front_running_lookback,
    ),
)
