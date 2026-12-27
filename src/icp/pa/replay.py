"""September 2026 replayed through pre-clearance, with planted breaches of the code of ethics.

The surveillance month (product 3) supplies the employees, their brokers' trade feeds and the firm's own orders. Each
employee trade gets the pre-clearance request a compliant employee would have made shortly before it, except where a
breach is planted. Replaying the requests answers two questions:

* **Prevent**: had pre-clearance been in place, which trades would have been refused? That includes the planted
  front-running and trading-ahead cases from product 3.
* **Detect**: which breaches does post-trade reconciliation of the broker feeds, the quarterly attestations and the
  probing monitor find?

Activity in September comes from the intraday order system data; activity in other months from the daily book of
record. Orders from the discretionary funds are taken as staged 15 to 90 minutes before their first child order.
"""

from __future__ import annotations

import random
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Any

from icp.core.calendars import US_MARKET
from icp.firm.model import AssetClass
from icp.pa.preclearance import (
    DEFAULT_POLICY,
    GENERIC,
    PA_ONLY,
    POLICIES,
    Activity,
    Decision,
    Holdings,
    Outcome,
    Policy,
    PreClearance,
    Request,
)
from icp.scenario import Scenario
from icp.surveillance.data import Execution, SurveillanceData
from icp.surveillance.simulate import EMPLOYEES

QUARTER_END = date(2026, 9, 30)
ATTESTATION_DUE = QUARTER_END + timedelta(days=30)
STATUS_DATE = date(2026, 11, 6)
UNDECLARED = "PA-03-B"
PROBING_ISSUERS = 6  # refusals for this many different issuers within five trading days suggest probing


@dataclass(frozen=True)
class Planted:
    id: str
    kind: str
    employee: str
    description: str
    expected_layer: str


@dataclass
class Month:
    scenario: Scenario
    data: SurveillanceData
    activity: Activity
    trades: list[Execution]  # broker feeds, including planted extra trades
    requests: list[Request]
    holdings: Holdings
    planted: list[Planted]
    trade_flags: dict[str, str] = field(default_factory=dict)  # trade id -> planted id for trades that breach
    request_for: dict[str, str] = field(default_factory=dict)  # trade id -> request id made for it
    attestations: dict[str, tuple[date | None, set[str]]] = field(default_factory=dict)
    holdings_reports: dict[str, date] = field(default_factory=dict)
    review_outcomes: dict[str, Outcome] = field(default_factory=dict)  # request id -> compliance's decision

    @property
    def desks(self) -> dict[str, str]:
        return {e.id: e.desk for e in EMPLOYEES}

    @property
    def accounts(self) -> dict[str, set[str]]:
        return {e.id: {e.pa_account} for e in EMPLOYEES}


def _activity(scenario: Scenario, data: SurveillanceData, seed: int) -> Activity:
    rng = random.Random(seed * 7_331 + 5)
    act = Activity()
    first: dict[str, Any] = {}
    last: dict[str, datetime] = {}
    for e in data.orders:
        if e.account.startswith("PA-"):
            continue
        if e.parent_id not in first or e.ts < first[e.parent_id].ts:
            first[e.parent_id] = e
        last[e.parent_id] = max(e.ts, last.get(e.parent_id, e.ts))
    for x in data.executions:
        last[x.parent_id] = max(x.ts, last.get(x.parent_id, x.ts))
    for pid, e in sorted(first.items()):
        lead = timedelta(minutes=rng.uniform(15, 90)) if e.account in ("GEF", "CRD") else timedelta(0)
        act.working[data.issuer_of[e.instrument_id]].append((e.ts - lead, last[pid], e.account, e.side))
    for x in data.executions:
        if not x.account.startswith("PA-"):
            act.executed[data.issuer_of[x.instrument_id]].append((x.day, x.account, x.desk))
    september = set(data.days)
    h = scenario.history
    for o in h.orders:
        inst = scenario.ref.instruments[o.instrument_id]
        if h.status[o.id] == "filled" and o.trade_date not in september and inst.issuer_id:
            act.executed[inst.issuer_id].append((o.trade_date, o.fund_id, o.desk_id))
    act.finish()
    return act


def build_month(scenario: Scenario, data: SurveillanceData, seed: int = 7) -> Month:
    rng = random.Random(seed * 9_973 + 1)
    activity = _activity(scenario, data, seed)
    planted = [
        Planted("FR-1", "front-running (product 3)", "emp-02", "bought 14 minutes before a block buy by GEF", "pre-clearance"),
        Planted("FR-2", "front-running (product 3)", "emp-04", "bought 38 minutes before a block buy by GEF", "pre-clearance"),
        Planted("FR-3", "front-running (product 3)", "emp-02", "bought the trading day before a block buy by GEF", "pre-clearance"),
        Planted("TA-2", "trading ahead (product 3)", "emp-09", "bought during confidential merger talks", "pre-clearance"),
        Planted("V1", "no pre-clearance", "", "two trades with no request at all", "post-trade"),
        Planted("V2", "undeclared account", "emp-03", "a trade in an account the employee never declared", "post-trade"),
        Planted("V3", "approval expired", "", "traded two days after the approval", "post-trade"),
        Planted("V4", "quantity above approval", "", "traded three times the approved quantity", "post-trade"),
        Planted("V5", "traded after a refusal", "emp-07", "sold 12 days after buying although refused", "post-trade"),
        Planted("V6", "restricted issuer via an option", "emp-10", "asked to buy a call on a restricted issuer", "pre-clearance"),
        Planted("V7", "trade missing from attestation", "emp-04", "left a trade out of the quarterly report", "attestation"),
        Planted("V8", "late attestation", "emp-06", "quarterly report filed after the deadline", "attestation"),
        Planted("V9", "missing attestation", "emp-12", "no quarterly report", "attestation"),
        Planted("V10", "holdings report overdue", "emp-11", "annual holdings report more than a year old", "attestation"),
        Planted("P1", "probing", "emp-05", "six requests in three days in names the firm trades", "probing monitor"),
    ]  # fmt: skip
    ref, prices = scenario.ref, scenario.prices
    trades = sorted(data.pa_trades, key=lambda x: (x.ts, x.id))
    case_trades = {next(iter(c.event_ids)): c.id for c in data.cases if c.account.startswith("PA-")}

    def feed_trade(tid: str, emp: str, account: str, issuer: str, side: str, qty: int, d: date, at: time) -> Execution:
        inst = ref.equity_of(issuer).id
        ts = US_MARKET.at(d, at.hour, at.minute)
        return Execution(tid, ts, f"O-{tid}", f"P-{tid}", account, emp, data.employees[emp].desk, inst, side, qty,
                         round(prices.close(inst, d), 2), "broker", "broker")  # fmt: skip

    extras = [
        feed_trade("XPA-V2", "emp-03", UNDECLARED, "US10", "buy", 300, date(2026, 9, 16), time(11, 0)),
        feed_trade("XPA-V5a", "emp-07", "PA-07", "US13", "buy", 400, date(2026, 9, 3), time(10, 0)),
        feed_trade("XPA-V5b", "emp-07", "PA-07", "US13", "sell", 400, date(2026, 9, 15), time(10, 30)),
    ]

    def pa_only(
        tid: str, emp: str, instrument: str, qty: int, price: float, d: date, at: time, side: str = "buy"
    ) -> Execution:
        account = data.employees[emp].pa_account
        return Execution(tid, US_MARKET.at(d, at.hour, at.minute), f"O-{tid}", f"P-{tid}", account, emp,
                         data.employees[emp].desk, instrument, side, qty, price, "broker", "broker")  # fmt: skip

    etf = pa_only("XPA-E1", "emp-11", "SYN-ETF-1", 50, 412.0, date(2026, 9, 10), time(12, 0))
    ipo = pa_only("XPA-E2", "emp-10", "SYN-IPO-1", 100, 18.0, date(2026, 9, 24), time(9, 45))
    other = []  # most personal trading is in companies the firm neither covers nor trades
    names = sorted(k for k in PA_ONLY if k.startswith("SYN-STK"))
    price = {k: round(rng.uniform(20, 200), 2) for k in names}
    for e in EMPLOYEES:
        for j in range(rng.randint(4, 8)):
            d = rng.choice(data.days)
            inst = rng.choice(names)
            at = time(rng.randint(10, 15), rng.choice((0, 15, 30, 45)))
            side = "sell" if rng.random() < 0.3 else "buy"
            other.append(pa_only(f"XPO-{e.id[-2:]}-{j}", e.id, inst, rng.randint(1, 10) * 50, price[inst], d, at, side))
    trades = sorted([*trades, *extras, etf, ipo, *other], key=lambda x: (x.ts, x.id))
    plain = [t for t in trades if t.id.startswith("XPO")]
    flags = {
        plain[5].id: "V1",
        plain[40].id: "V1",
        plain[20].id: "V3",
        plain[27].id: "V4",
        "XPA-V2": "V2",
        "XPA-V5b": "V5",
    }
    holdings = Holdings()
    position: Counter[tuple[str, str]] = Counter()
    for t in trades:
        key = (t.trader, t.instrument_id)
        if t.side == "sell" and position[key] < t.quantity and t.id != "XPA-V5b" and t.id not in case_trades:
            topup = (t.quantity - position[key] + 99) // 100 * 100 + 100
            holdings.add(t.trader, t.instrument_id, date(2026, 6, 1), topup)
            position[key] += topup
        position[key] += t.quantity if t.side == "buy" else -t.quantity
    requests, request_for = [], {}
    n = 0
    for t in trades:
        if flags.get(t.id) in ("V1", "V2"):
            continue
        n += 1
        lead = timedelta(minutes=rng.uniform(5, 120))
        ts = max(t.ts - lead, datetime.combine(t.ts.date(), time(8, 0), tzinfo=t.ts.tzinfo))
        qty = t.quantity
        if flags.get(t.id) == "V3":  # asked two days earlier; the approval lapsed at midnight
            ts = datetime.combine(US_MARKET.roll_back(t.ts.date() - timedelta(days=2)), time(10, 0), tzinfo=t.ts.tzinfo)
        if flags.get(t.id) == "V4":
            qty = max(1, t.quantity // 3)
        req = Request(f"REQ-{n:04d}", ts, t.trader, t.account, t.instrument_id, t.side, qty)
        requests.append(req)
        request_for[t.id] = req.id
    option = next(i for i in ref.instruments_of("US08") if i.asset_class is AssetClass.OPTION)
    requests.append(Request("REQ-V6", US_MARKET.at(date(2026, 9, 9), 10, 15), "emp-10", "PA-10", option.id, "buy", 5))
    for i, issuer in enumerate(("US02", "US04", "US09", "US14", "US17", "US26")):
        d = US_MARKET.add_business_days(date(2026, 9, 21), i // 2)
        requests.append(Request(f"REQ-P1-{i + 1}", US_MARKET.at(d, 11 + 2 * (i % 2), 0), "emp-05", "PA-05",
                                ref.equity_of(issuer).id, "buy", 200))  # fmt: skip
    requests.sort(key=lambda r: (r.ts, r.id))
    attested: dict[str, tuple[date | None, set[str]]] = {}
    for e in EMPLOYEES:
        mine = {t.id for t in trades if t.trader == e.id and t.account == e.pa_account and t.ts.date() <= QUARTER_END}
        submitted: date | None = date(2026, 10, 15) + timedelta(days=int(e.id[-2:]) % 10)
        if e.id == "emp-04":
            mine.discard(sorted(mine)[0])
        if e.id == "emp-06":
            submitted = date(2026, 11, 3)
        if e.id == "emp-12":
            submitted = None
        attested[e.id] = (submitted, mine)
    holdings_reports = {e.id: date(2026, 2, 1) + timedelta(days=7 * int(e.id[-2:])) for e in EMPLOYEES}
    holdings_reports["emp-11"] = date(2025, 9, 15)
    month = Month(
        scenario, data, activity, trades, requests, holdings, planted, flags, request_for, attested, holdings_reports
    )
    month.trade_flags.update(case_trades)
    return month


# ---------------------------------------------------------------------------------------------- replay
@dataclass
class Replay:
    policy: Policy
    decisions: dict[str, Decision]
    breaks: list[dict[str, Any]]
    prevented: list[str]  # trade ids that would not have happened
    reviews: list[dict[str, Any]]  # look-forward reviews for possible disgorgement
    probing: list[dict[str, Any]]
    attestation_findings: list[dict[str, Any]]


def replay(month: Month, policy: Policy = DEFAULT_POLICY) -> Replay:
    holdings = Holdings()
    for key, lots in month.holdings.lots.items():
        for d, q in lots:
            holdings.add(key[0], key[1], d, q)
    service = PreClearance(policy, month.scenario.ref, month.scenario.lists, month.activity, holdings, month.desks)
    events: list[tuple[datetime, int, Any]] = [(r.ts, 0, r) for r in month.requests] + [
        (t.ts, 1, t) for t in month.trades
    ]
    decisions: dict[str, Decision] = {}
    prevented, breaks, reviews = [], [], []
    for _, kind, item in sorted(events, key=lambda x: (x[0], x[1])):
        if kind == 0:
            decision = service.decide(item)
            if (
                decision.outcome is Outcome.REVIEW
            ):  # compliance reviews new issues and approves them; others are refused
                approved = "new issue" in dict(decision.reasons)
                decision = Decision(item, Outcome.APPROVED if approved else Outcome.DENIED,
                                    "Approved by compliance." if approved else GENERIC, decision.reasons)  # fmt: skip
            decisions[item.id] = decision
            continue
        trade: Execution = item
        planted = month.trade_flags.get(trade.id)
        req_id = month.request_for.get(trade.id)
        decision = decisions.get(req_id) if req_id else None
        complies = planted not in ("V1", "V2", "V3", "V4", "V5")
        if decision is not None and decision.outcome is Outcome.DENIED and complies:
            prevented.append(trade.id)
            continue
        found = []
        if trade.account not in month.accounts.get(trade.trader, set()):
            found.append("undeclared account")
        if decision is None:
            found.append("no pre-clearance")
        elif decision.outcome is Outcome.DENIED:
            found.append("traded after a refusal")
        elif decision.outcome is Outcome.APPROVED:
            if decision.request.ts.date() != trade.ts.date():
                found.append("outside the approval window")
            if trade.quantity > decision.request.quantity:
                found.append("quantity above approval")
        if trade.side == "sell":
            since = trade.ts.date() - timedelta(days=policy.holding_period(trade.ts.date()))
            if (
                holdings.held(trade.trader, trade.instrument_id)
                - holdings.bought_since(trade.trader, trade.instrument_id, since)
                < trade.quantity
            ):
                found.append("holding period")
        holdings.add(
            trade.trader,
            trade.instrument_id,
            trade.ts.date(),
            trade.quantity if trade.side == "buy" else -trade.quantity,
        )
        if found:
            breaks.append({"trade": trade.id, "employee": trade.trader, "date": trade.ts.date().isoformat(),
                           "findings": found, "planted": planted or ""})  # fmt: skip
        issuer = service.issuer_of(trade.instrument_id)
        if issuer:
            after = month.activity.executed_between(
                issuer, trade.ts.date() + timedelta(days=1), trade.ts.date() + timedelta(days=policy.look_forward_days)
            )
            if after:
                reviews.append({"trade": trade.id, "employee": trade.trader, "issuer": issuer, "fund_traded": after[0][0].isoformat(),
                                "planted": planted or ""})  # fmt: skip
    probing = []
    by_emp: dict[str, list[tuple[date, str]]] = defaultdict(list)
    for d in decisions.values():
        if d.message == GENERIC:
            by_emp[d.request.employee].append((d.request.ts.date(), service.issuer_of(d.request.instrument_id) or ""))
    for emp, refusals in sorted(by_emp.items()):
        refusals.sort()
        for start, _ in refusals:
            window = [(d, i) for d, i in refusals if start <= d <= US_MARKET.add_business_days(start, 4)]
            if len({i for _, i in window}) >= PROBING_ISSUERS:
                probing.append(
                    {"employee": emp, "from": start.isoformat(), "issuers_refused": len({i for _, i in window})}
                )
                break
    findings = []
    feed = {t.id: t for t in month.trades}
    for emp, (submitted, listed) in sorted(month.attestations.items()):
        if submitted is None:
            findings.append({"employee": emp, "finding": "quarterly report missing"})
        elif submitted > ATTESTATION_DUE:
            findings.append({"employee": emp, "finding": f"quarterly report late ({submitted})"})
        in_feed = {t.id for t in feed.values() if t.trader == emp and t.ts.date() <= QUARTER_END}
        missing = in_feed - listed
        if submitted is not None and missing:
            findings.append(
                {"employee": emp, "finding": f"{len(missing)} trade(s) in broker feeds but not in the quarterly report"}
            )
    for emp, last in sorted(month.holdings_reports.items()):
        if (STATUS_DATE - last).days > 365:
            findings.append({"employee": emp, "finding": f"annual holdings report overdue (last {last})"})
    return Replay(policy, decisions, breaks, prevented, reviews, probing, findings)


def evaluate(month: Month, policy: Policy = DEFAULT_POLICY) -> dict[str, Any]:
    r = replay(month, policy)
    rows = []
    for p in month.planted:
        caught = []
        if p.id in ("FR-1", "FR-2", "FR-3", "TA-2"):
            tid = next(t for t, c in month.trade_flags.items() if c == p.id)
            if tid in r.prevented:
                rule = r.decisions[month.request_for[tid]].reasons[0][0]
                caught.append(f"pre-clearance ({rule})")
            if any(b["trade"] == tid for b in r.breaks):
                caught.append("post-trade")
            if any(v["trade"] == tid for v in r.reviews):
                caught.append("look-forward review")
        elif p.id == "V6":
            d = r.decisions["REQ-V6"]
            if d.outcome is Outcome.DENIED:
                caught.append(f"pre-clearance ({d.reasons[0][0]})")
        elif p.id in ("V1", "V2", "V3", "V4", "V5"):
            hits = [b for b in r.breaks if b["planted"] == p.id]
            if hits:
                caught.append("post-trade: " + ", ".join(sorted({f for b in hits for f in b["findings"]})))
        elif p.id in ("V7", "V8", "V9", "V10"):
            if any(f["employee"] == p.employee for f in r.attestation_findings):
                caught.append("attestation tracker")
        elif p.id == "P1" and any(x["employee"] == p.employee for x in r.probing):
            caught.append("probing monitor")
        rows.append({"id": p.id, "kind": p.kind, "description": p.description, "expected": p.expected_layer,
                     "caught_by": caught})  # fmt: skip
    outcomes = Counter(d.outcome.value for d in r.decisions.values())
    messages = Counter(d.message for d in r.decisions.values() if d.outcome is Outcome.DENIED)
    unplanted = [b for b in r.breaks if not b["planted"]]
    return {
        "policy": policy.name, "requests": len(r.decisions), "outcomes": dict(outcomes),
        "trades": len(month.trades), "prevented": len(r.prevented), "breaks": len(r.breaks),
        "breaks_on_unplanted_trades": len(unplanted), "unplanted_findings": dict(Counter(f for b in unplanted for f in b["findings"])),
        "look_forward_reviews": len(r.reviews), "probing_alerts": r.probing, "attestation_findings": r.attestation_findings,
        "planted": rows, "planted_caught": sum(bool(x["caught_by"]) for x in rows),
        "denial_messages": len(messages), "generic_denials": messages.get(GENERIC, 0),
    }  # fmt: skip


def compare_policies(month: Month) -> list[dict[str, Any]]:
    out = []
    for policy in POLICIES:
        r = replay(month, policy)
        equity = [d for d in r.decisions.values() if d.request.id.startswith("REQ-0")]
        approved = sum(d.outcome is Outcome.APPROVED for d in equity)
        cases = ("FR-1", "FR-2", "FR-3", "TA-2")
        stopped = [c for c in cases if next(t for t, x in month.trade_flags.items() if x == c) in r.prevented]
        by_desk: dict[str, list[bool]] = defaultdict(list)
        for d in equity:
            by_desk[month.desks[d.request.employee]].append(d.outcome is Outcome.APPROVED)
        out.append({
            "policy": policy.name, "requests": len(equity), "approved_pct": round(100 * approved / len(equity), 1),
            "cases_prevented": stopped,
            "approval_by_desk_pct": {k: round(100 * sum(v) / len(v), 1) for k, v in sorted(by_desk.items())},
        })  # fmt: skip
    return out
