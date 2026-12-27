"""The factory: last quarter's transaction reporting as it ran, and the controls that find what went wrong.

As it ran, each trading day's batch came out of the production pipeline, went through the firm's own validation and
was sent to the regulator's gateway at 18:00 London on the next working day by the scheduler's calendar. Reports that
failed validation were repaired and sent the next working evening; reports the gateway rejected were resent the
next working evening once the cause was fixed. Those were the firm's only two controls.

The factory adds five: completeness and accuracy reconciliation against the golden sources two working days after
the trade, distribution monitors that need no golden source, a timeliness check on the right calendar, and a watch on
LEI renewals. ``evaluate`` reports which control first found each planted defect, and when.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from icp.core.calendars import UK_MARKET
from icp.reporting.identifiers import OFF_VENUE, REPORTING_ENTITY, instrument_reference, lei_registry
from icp.reporting.transactions import (
    DEFECTS,
    Gateway,
    Sources,
    TxReport,
    as_run,
    deadline,
    expected,
    next_uk_evening,
    scheduled_submission,
    validate,
)
from icp.scenario import Scenario

CONTROLS = {
    "C1": "Firm's own validation before sending",
    "C2": "Regulator gateway validation",
    "C3": "Completeness reconciliation (T+2)",
    "C4": "Accuracy reconciliation (T+2)",
    "C5": "Distribution monitors",
    "C6": "Timeliness check (UK calendar)",
    "C7": "LEI renewal watch (30 days)",
}
EXISTING = ("C1", "C2")
MISSING, DUPLICATES, LATE = "missing reports", "duplicate or unexpected reports", "reported late"
SHORTS, VOLUME, OFF_VENUE_SHARE, HOURS = (
    "no short sales flagged although the order system shows some",
    "more reports than executions",
    "share of off-venue reports jumped",
    "execution times outside venue hours",
)
# The findings each defect can produce. A control finds a defect when it raises one of these on records it touched.
SIGNATURES: dict[str, set[tuple[str, str]]] = {
    "D1": {
        ("C1", "V-CAPACITY"),
        ("C4", "field mismatch: buyer"),
        ("C4", "field mismatch: seller"),
        ("C3", MISSING),
        ("C6", LATE),
    },
    "D2": {("C4", "field mismatch: short_selling"), ("C5", SHORTS)},
    "D3": {("C3", DUPLICATES), ("C5", VOLUME)},
    "D4": {("C4", "field mismatch: venue"), ("C5", OFF_VENUE_SHARE)},
    "D5": {("C3", MISSING)},
    "D6": {("C4", "field mismatch: trading_time"), ("C5", HOURS)},
    "D7": {
        ("C2", "G-LEI-EXEC"),
        ("C3", MISSING),
        ("C6", LATE),
        ("C7", "reporting entity's LEI renewal due within 30 days"),
    },
    "D8": {("C3", MISSING), ("C6", LATE)},
}
VENUE_HOURS_UTC = {"ZUKL": (7, 16), "ZEUL": (7, 16)}  # widest UTC window of the London and Paris sessions


@dataclass
class Detection:
    control: str
    day: date
    reason: str
    sources: frozenset[str]


@dataclass
class QuarterRun:
    sources: Sources
    expected: dict[str, TxReport]  # source order id -> the report the rules require
    produced: dict[date, list[TxReport]]  # trade date -> what the pipeline produced
    accepted: dict[str, tuple[TxReport, datetime]]  # trn -> report and when the gateway accepted it
    attempts: list[tuple[datetime, TxReport, str | None]] = field(default_factory=list)
    held: list[tuple[datetime, TxReport, str]] = field(default_factory=list)  # failed the firm's validation

    def first_acceptance(self) -> dict[str, datetime]:
        """Source order id -> when its first report was accepted."""
        out: dict[str, datetime] = {}
        for report, at in self.accepted.values():
            out[report.source] = min(at, out.get(report.source, at))
        return out


def run_quarter(scenario: Scenario) -> QuarterRun:
    src = Sources(scenario, lei_registry(scenario.ref), instrument_reference(scenario.ref))
    gateway = Gateway(src.leis, src.instruments)
    fills = src.fills()
    expected_reports = {r.source: r for o in fills if (r := expected(src, o)) is not None}
    produced: dict[date, list[TxReport]] = defaultdict(list)
    for order in fills:
        produced[order.trade_date].extend(as_run(src, order))
    queue: list[tuple[datetime, TxReport]] = []
    for day, reports in produced.items():
        queue += [(scheduled_submission(day, d8=True), r) for r in reports]
    run = QuarterRun(src, expected_reports, dict(produced), {})
    while queue:
        queue.sort(key=lambda x: (x[0], x[1].trn))
        at, report = queue.pop(0)
        findings = validate(report, at)
        if findings:  # held and repaired from the golden source, then sent the next working evening
            run.held.append((at, report, findings[0].rule))
            queue.append((next_uk_evening(at), expected_reports[report.source]))
            continue
        ((_, reason),) = gateway.receive([report], at)
        run.attempts.append((at, report, reason))
        if reason is None:
            run.accepted[report.trn] = (report, at)
        else:
            retry = next_uk_evening(at)
            while src.leis.status_on(report.executing_entity, retry.date()) != "ISSUED":
                retry = next_uk_evening(retry)
            queue.append((retry, report))
    return run


# ---------------------------------------------------------------------------------------------- controls
def _t_plus(d: date, n: int) -> date:
    return UK_MARKET.add_business_days(d, n)


def detections(run: QuarterRun) -> list[Detection]:
    out: list[Detection] = []
    src = run.sources
    # C1 and C2: what the as-run process itself flagged
    for at, report, rule in run.held:
        out.append(Detection("C1", at.date(), rule, frozenset([report.source])))
    for at, report, reason in run.attempts:
        if reason:
            out.append(Detection("C2", at.date(), reason, frozenset([report.source])))
    # C3 and C4: reconciliation of each trade date two working days later
    by_day_expected: dict[date, list[TxReport]] = defaultdict(list)
    for r in run.expected.values():
        by_day_expected[r.trade_date].append(r)
    for day, wanted in sorted(by_day_expected.items()):
        check = _t_plus(day, 2)
        cutoff = UK_MARKET.at(check, 7, 0)
        accepted = [(r, at) for r, at in run.accepted.values() if r.trade_date == day and at <= cutoff]
        seen = Counter(r.source for r, _ in accepted)
        missing = {r.source for r in wanted} - set(seen)
        extra = {s for s, n in seen.items() if n > 1} | {r.source for r, _ in accepted if r.source not in run.expected}
        if missing:
            out.append(Detection("C3", check, MISSING, frozenset(missing)))
        if extra:
            out.append(Detection("C3", check, DUPLICATES, frozenset(extra)))
        for field_name in TxReport.FIELDS:
            wrong = {
                r.source for r, _ in accepted if getattr(r, field_name) != getattr(run.expected[r.source], field_name)
            }
            if wrong:
                out.append(Detection("C4", check, f"field mismatch: {field_name}", frozenset(wrong)))
    # C5: monitors on each produced batch, against counts from the source systems only
    source_counts = Counter(
        o.trade_date for o in src.fills() if any(r.source == o.id for r in run.produced.get(o.trade_date, []))
    )
    for day, reports in sorted(run.produced.items()):
        sent = scheduled_submission(day, d8=True).date()
        if source_counts[day] and len(reports) > source_counts[day]:
            out.append(Detection("C5", sent, VOLUME, frozenset(r.source for r in reports)))
        shorts = [o.id for o in src.fills() if o.trade_date == day and o.side.value == "short"]
        if shorts and not any(r.short_selling == "SESH" for r in reports):
            out.append(Detection("C5", sent, SHORTS, frozenset(shorts)))
        on_venue = [r for r in reports if r.venue in VENUE_HOURS_UTC or r.venue == OFF_VENUE]
        off = [r for r in on_venue if r.venue == OFF_VENUE]
        if on_venue and len(off) / len(on_venue) > 0.05:
            out.append(Detection("C5", sent, OFF_VENUE_SHARE, frozenset(r.source for r in off)))
        late = [
            r
            for r in reports
            if not (
                VENUE_HOURS_UTC.get(r.venue, (0, 24))[0]
                <= int(r.trading_time[11:13])
                < VENUE_HOURS_UTC.get(r.venue, (0, 24))[1]
            )
        ]
        if late:
            out.append(Detection("C5", sent, HOURS, frozenset(r.source for r in late)))
    # C6: timeliness on the UK calendar
    first = run.first_acceptance()
    for r in run.expected.values():
        due = deadline(r.trade_date)
        when = first.get(r.source)
        if when is not None and when > due:
            out.append(Detection("C6", UK_MARKET.add_business_days(due.date(), 1), LATE, frozenset([r.source])))
    # C7: the LEI renewal watch, run every working day of the quarter
    days = sorted(run.produced)
    reporting_lei = src.leis.by_name[REPORTING_ENTITY]
    for d in UK_MARKET.business_days(days[0], days[-1]):
        if any(rec.lei == reporting_lei for rec in src.leis.expiring(d)):
            out.append(Detection("C7", d, "reporting entity's LEI renewal due within 30 days", frozenset()))
            break
    return out


def affected(run: QuarterRun) -> dict[str, set[str]]:
    """Source order ids each planted defect touched, found by comparing what ran with what the rules require."""
    out: dict[str, set[str]] = {d.id: set() for d in DEFECTS}
    for day, reports in run.produced.items():
        counts = Counter(r.source for r in reports)
        for r in reports:
            want = run.expected[r.source]
            if r.buyer != want.buyer or r.seller != want.seller:
                out["D1"].add(r.source)
            if r.short_selling != want.short_selling:
                out["D2"].add(r.source)
            if counts[r.source] > 1:
                out["D3"].add(r.source)
            if r.venue != want.venue:
                out["D4"].add(r.source)
            if r.trading_time != want.trading_time:
                out["D6"].add(r.source)
        produced = set(counts)
        out["D5"] |= {s for s, r in run.expected.items() if r.trade_date == day and s not in produced}
    out["D5"] |= {s for s, r in run.expected.items() if r.trade_date not in run.produced}
    for _, report, reason in run.attempts:
        if reason == "G-LEI-EXEC":
            out["D7"].add(report.source)
    for r in run.expected.values():
        if scheduled_submission(r.trade_date, d8=True) > deadline(r.trade_date):
            out["D8"].add(r.source)
    return out


def evaluate(run: QuarterRun) -> dict[str, Any]:
    found = detections(run)
    touched = affected(run)
    rows = []
    for defect in DEFECTS:
        hits: dict[str, date] = {}
        for det in found:
            if (det.control, det.reason) not in SIGNATURES[defect.id]:
                continue
            if det.sources & touched[defect.id] or (not det.sources and det.control == "C7"):
                hits[det.control] = min(det.day, hits.get(det.control, det.day))
        first_any = min(hits.values()) if hits else None
        existing = [hits[c] for c in EXISTING if c in hits]
        rows.append({
            "defect": defect.id, "title": defect.title, "kind": defect.kind, "start": defect.start.isoformat(),
            "end": defect.end.isoformat(), "reports_affected": len(touched[defect.id]),
            "detected_by": {c: hits[c].isoformat() for c in sorted(hits)},
            "first_detection": first_any.isoformat() if first_any else None,
            "days_to_detect": (first_any - defect.start).days if first_any else None,
            "found_by_existing_controls": bool(existing),
        })  # fmt: skip
    first = run.first_acceptance()
    late = [s for s, r in run.expected.items() if s in first and first[s] > deadline(r.trade_date)]
    never = [s for s in run.expected if s not in first]
    return {
        "executions_in_scope": len(run.expected),
        "reports_produced": sum(len(v) for v in run.produced.values()),
        "reports_accepted": len(run.accepted),
        "rejections": dict(Counter(reason for _, _, reason in run.attempts if reason)),
        "held_by_own_validation": dict(Counter(rule for _, _, rule in run.held)),
        "late": len(late),
        "never_reported": len(never),
        "defects": rows,
        "controls": CONTROLS,
    }


# ---------------------------------------------------------------------------------------------- remediation
@dataclass(frozen=True)
class Remediation:
    defect: str
    cancels: int
    new_reports: int
    notify_regulator: bool
    reason: str


def remediation(run: QuarterRun) -> list[Remediation]:
    """Back-reporting needed per defect. The FCA expects an errors and omissions notification for any error or omission
    a firm finds in its transaction reports, including reports never sent, so every defect that touched a report gets
    one, stating when the problem first occurred and how many reports it affected."""
    touched = affected(run)
    accepted_by_source: dict[str, list[TxReport]] = defaultdict(list)
    for report, _ in run.accepted.values():
        accepted_by_source[report.source].append(report)
    out = []
    for defect in DEFECTS:
        sources = touched[defect.id]
        cancels = new = 0
        if defect.id in ("D2", "D4", "D6"):
            wrong = [r for s in sources for r in accepted_by_source[s] if r != run.expected[s]]
            cancels, new = len(wrong), len(wrong)
        elif defect.id == "D3":
            cancels = sum(len(accepted_by_source[s]) - 1 for s in sources if len(accepted_by_source[s]) > 1)
        elif defect.id == "D5":
            new = len(sources)
        span = len(UK_MARKET.business_days(defect.start, defect.end))
        fix = (
            "late reports, already corrected"
            if not (cancels or new)
            else "cancel and resubmit"
            if cancels and new
            else "cancel duplicates"
            if cancels
            else "submit the missing reports"
        )
        reason = f"{len(sources)} reports over {span} working day{'s' if span != 1 else ''} from {defect.start}: {fix}"
        out.append(Remediation(defect.id, cancels, new, bool(sources), reason))
    return out


def notification(defect_id: str, run: QuarterRun, prepared: date) -> str:
    """A draft errors-and-omissions notification for compliance to review. The platform never sends it."""
    defect = next(d for d in DEFECTS if d.id == defect_id)
    fix = next(r for r in remediation(run) if r.defect == defect_id)
    n = len(affected(run)[defect_id])
    return (
        f"DRAFT - errors and omissions notification - not sent\n"
        f"Firm: {REPORTING_ENTITY}\nIssue: {defect.title}\nPeriod: {defect.start} to {defect.end}\n"
        f"Transaction reports affected: {n:,}\nRemediation: {fix.cancels:,} cancellations and {fix.new_reports:,} new reports\n"
        f"Prepared: {prepared:%Y-%m-%d} (requires compliance officer approval)"
    )
