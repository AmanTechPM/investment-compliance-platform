"""Triage: from an extracted item to an owned, dated change with evidence.

Each item is screened against the firm's profile (does it apply here?), mapped to the controls that cover its topics,
and threaded with earlier items about the same thing: a consultation and its final rules, a rule and each extension
of its compliance date, a news story and the publication it reports. A thread's dates come from its latest official
item, so an extension replaces the date it extends and a news echo never sets one.

A thread's status follows from evidence:

- ``not applicable``, ``monitor`` (speeches) or ``review`` (nothing recognisable, or a model answer that failed
  grounding) when screening says so;
- ``routed`` when every topic belongs outside compliance technology (settlement, technology risk);
- ``open`` when a topic has no control, when no requirement test has been written yet, or when a test fails;
- ``ready`` (dated) or ``assessed`` (guidance without a date) when every requirement test passes.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from itertools import combinations
from typing import Any

from icp.core.approvals import ApprovalQueue
from icp.core.audit import AuditLog
from icp.core.entitlements import Principal, Role
from icp.pretrade.drafting import RuleChangeQueue
from icp.pretrade.rules import Rule, Severity
from icp.radar.corpus import AS_OF, Item
from icp.radar.extract import Extraction, Extractor
from icp.radar.inventory import (
    NOT_EXPOSED,
    PROFILE,
    REQUIREMENTS,
    ROUTES,
    Control,
    Entity,
    Platform,
    Requirement,
    exposure,
    inventory,
)

UNASSIGNED = "Compliance technology (unassigned)"


@dataclass(frozen=True)
class Triaged:
    item: Item
    extraction: Extraction
    applicable: str
    reason: str
    controls: tuple[str, ...]
    thread: str = ""
    status: str = ""


@dataclass(frozen=True)
class TestResult:
    control: str
    requirement: str
    passed: bool
    evidence: str


@dataclass(frozen=True)
class Thread:
    id: str
    items: tuple[Triaged, ...]
    status: str
    reason: str
    owner: str
    date_kind: str
    governing: date | None
    controls: tuple[str, ...]
    tests: tuple[TestResult, ...] = field(default=())

    @property
    def lead(self) -> Triaged:
        return _lead(list(self.items))

    def days_remaining(self, as_of: date = AS_OF) -> int | None:
        return (self.governing - as_of).days if self.governing else None


def _lead(members: list[Triaged]) -> Triaged:
    """The latest official item: news reports what others published, so it never leads."""
    official = [t for t in members if t.extraction.doc_type != "news"] or members
    return max(official, key=lambda t: (t.item.published, t.item.id))


class Radar:
    def __init__(
        self,
        platform: Platform | None = None,
        profile: tuple[Entity, ...] = PROFILE,
        requirements: tuple[Requirement, ...] = REQUIREMENTS,
    ) -> None:
        self.platform = platform or Platform.current()
        self.controls: dict[str, Control] = inventory(self.platform)
        self.exposure = exposure(profile)
        self.requirements = requirements

    # ------------------------------------------------------------------ per item
    def screen(self, x: Extraction) -> tuple[str, str]:
        if x.doc_type == "speech":
            return "monitor", "a speech sets no requirement"
        if not x.jurisdiction or not x.topics:
            return "review", "no jurisdiction or no recognisable topic: a person must triage it"
        if x.jurisdiction not in self.exposure:
            return "not applicable", f"the firm has no regulated presence in {x.jurisdiction}"
        hits = [t for t in x.topics if t in self.exposure[x.jurisdiction]]
        if hits:
            return "applicable", f"{x.jurisdiction}: the firm is exposed to {', '.join(hits)}"
        why = "; ".join(NOT_EXPOSED.get(t, f"no exposure to {t} in {x.jurisdiction}") for t in x.topics)
        return "not applicable", why

    def map_controls(self, x: Extraction) -> tuple[str, ...]:
        return tuple(
            sorted(c.id for c in self.controls.values() if any(c.covers_topic(x.jurisdiction, t) for t in x.topics))
        )

    def triage_item(self, item: Item, extractor: Extractor) -> Triaged:
        x = extractor.extract(item)
        applicable, reason = self.screen(x)
        controls = self.map_controls(x) if applicable == "applicable" else ()
        return Triaged(item, x, applicable, reason, controls)

    # ------------------------------------------------------------------ threads
    def thread_status(self, thread_id: str, members: list[Triaged]) -> Thread:
        lead = _lead(members)
        controls = tuple(sorted({c for t in members for c in t.controls}))
        dated = next(
            (t for t in sorted(members, key=lambda t: (t.item.published, t.item.id), reverse=True)
             if t.extraction.doc_type != "news" and (t.extraction.compliance or t.extraction.effective)),
            None,
        )  # fmt: skip
        kind = "" if dated is None else "compliance" if dated.extraction.compliance else "effective"
        governing = None if dated is None else dated.extraction.compliance or dated.extraction.effective

        def done(status: str, reason: str, owner: str, tests: tuple[TestResult, ...] = ()) -> Thread:
            return Thread(thread_id, tuple(members), status, reason, owner, kind, governing, controls, tests)

        flags = [f for t in members for f in t.extraction.flags]
        if flags:
            return done("review", "extraction failed grounding: " + "; ".join(flags), "Compliance (triage)")
        if lead.applicable != "applicable":
            return done(lead.applicable, lead.reason, "Compliance (triage)" if lead.applicable == "review" else "")
        topics = sorted({topic for t in members for topic in t.extraction.topics})
        jurisdiction = lead.extraction.jurisdiction
        ours = [t for t in topics if t not in ROUTES]
        if not ours:
            owners = sorted({ROUTES[t] for t in topics})
            return done("routed", f"outside compliance technology: {', '.join(topics)}", "; ".join(owners))
        uncovered = [t for t in ours if not any(self.controls[c].covers_topic(jurisdiction, t) for c in controls)]
        if uncovered:
            return done("open", f"no control covers {', '.join(uncovered)} ({jurisdiction})", UNASSIGNED)
        owner = "; ".join(sorted({self.controls[c].product for c in controls}))
        tests = tuple(
            TestResult(r.control, r.text, *r.check(self.platform)) for r in self.requirements if r.thread == thread_id
        )
        if not tests:
            return done("open", "no requirement test written yet", owner)
        failing = [t for t in tests if not t.passed]
        if failing:
            return done("open", "requirement test fails: " + "; ".join(t.evidence for t in failing), owner, tests)
        status = "ready" if governing else "assessed"
        return done(status, f"{len(tests)} requirement test(s) pass", owner, tests)

    def run(
        self, items: Iterable[Item], extractor: Extractor, *, threading: bool = True
    ) -> tuple[list[Triaged], list[Thread]]:
        triaged = sorted((self.triage_item(i, extractor) for i in items), key=lambda t: (t.item.published, t.item.id))
        groups: dict[Any, list[Triaged]] = defaultdict(list)
        for t in triaged:
            key = (t.extraction.jurisdiction, t.extraction.topics) if threading and t.extraction.topics else t.item.id
            groups[key].append(t)
        threads = [self.thread_status(members[0].item.id, members) for members in groups.values()]
        by_item = {t.item.id: th for th in threads for t in th.items}
        out = [replace(t, thread=by_item[t.item.id].id, status=by_item[t.item.id].status) for t in triaged]
        threads.sort(key=lambda th: (th.days_remaining() is None, th.days_remaining() or 0, th.id))
        return out, threads


# ------------------------------------------------------------------------------------------------ evaluation
def _pairs(groups: dict[str, str]) -> set[tuple[str, str]]:
    by_thread: dict[str, list[str]] = defaultdict(list)
    for item, thread in groups.items():
        by_thread[thread].append(item)
    return {tuple(sorted(p)) for members in by_thread.values() for p in combinations(members, 2)}  # type: ignore[misc]


def _ratio(hit: int, total: int) -> float:
    return round(hit / total, 3) if total else 1.0


def _got(t: Triaged, name: str) -> Any:
    return getattr(t.extraction, name) if name in ("doc_type", "effective", "compliance") else getattr(t, name)


def evaluate(triaged: list[Triaged], threads: list[Thread]) -> dict[str, Any]:
    """Compare a run with the signed-off triage, item by item."""
    n = len(triaged)
    fields = ("doc_type", "effective", "compliance", "applicable", "status")
    wrong = {f: [t.item.id for t in triaged if _got(t, f) != getattr(t.item.expected, f)] for f in fields}
    got = {(t.item.id, c) for t in triaged for c in t.controls}
    want = {(t.item.id, c) for t in triaged for c in t.item.expected.controls}
    got_pairs = _pairs({t.item.id: t.thread for t in triaged})
    want_pairs = _pairs({t.item.id: t.item.expected.thread for t in triaged})
    return {
        "items": n,
        **{f"{f}_correct": n - len(wrong[f]) for f in fields},
        "controls_precision": _ratio(len(got & want), len(got)),
        "controls_recall": _ratio(len(got & want), len(want)),
        "threads_precision": _ratio(len(got_pairs & want_pairs), len(got_pairs)),
        "threads_recall": _ratio(len(got_pairs & want_pairs), len(want_pairs)),
        "register_rows": len(threads),
        "open_past_date": sum(1 for th in threads if th.status == "open" and (th.days_remaining() or 0) < 0),
        "flagged_for_review": sum(1 for t in triaged if t.extraction.flags),
        "wrong": {f: ids for f, ids in wrong.items() if ids},
    }


def register(threads: list[Thread], as_of: date = AS_OF) -> list[dict[str, Any]]:
    rows = []
    for th in threads:
        lead = th.lead
        rows.append(
            {
                "thread": th.id,
                "items": [t.item.id for t in th.items],
                "title": lead.item.title,
                "url": lead.item.url,
                "jurisdiction": lead.extraction.jurisdiction,
                "status": th.status,
                "reason": th.reason,
                "owner": th.owner,
                "date_kind": th.date_kind,
                "date": th.governing.isoformat() if th.governing else None,
                "days_remaining": th.days_remaining(as_of),
                "controls": list(th.controls),
                "tests": [
                    {"control": r.control, "requirement": r.requirement, "passed": r.passed, "evidence": r.evidence}
                    for r in th.tests
                ],
            }
        )
    return rows


def status_counts(threads: list[Thread]) -> dict[str, int]:
    return dict(sorted(Counter(th.status for th in threads).items()))


def remediate_ownership_limit(radar: Radar, items: list[Item], extractor: Extractor) -> dict[str, Any]:
    """Close item S01 the way the platform closes any rule change: a maker proposes, a checker approves, and the
    requirement test is run again on the changed rulebook."""
    fixed_clock = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)
    approvals = ApprovalQueue(AuditLog(clock=lambda: fixed_clock))
    queue = RuleChangeQueue(radar.platform.rulebook, approvals)
    rule = Rule(
        "FIRM-OWN-12.0",
        "Firm-wide ownership at or below 12%",
        "ownership_limit",
        Severity.BLOCK,
        {"max_pct_outstanding": 12.0},
        "Risk committee decision (synthetic), 1 December 2026: firm-wide ownership limit lowered to 12%",
        effective_from=date(2027, 2, 1),
    )
    analyst, officer = Principal("analyst-1", Role.COMPLIANCE_ANALYST), Principal("officer-1", Role.COMPLIANCE_OFFICER)
    before = {th.id: th for th in radar.run(items, extractor)[1]}["S01"]
    request = queue.propose(
        rule, analyst, "Regulatory change radar item S01: new firm-wide ownership limit", {"radar": "S01"}
    )
    approvals.approve(request.id, officer)
    after_radar = Radar(replace(radar.platform, rulebook=queue.rulebook), requirements=radar.requirements)
    after = {th.id: th for th in after_radar.run(items, extractor)[1]}["S01"]
    return {
        "item": "S01",
        "change": f"new rule {rule.id} ({rule.params['max_pct_outstanding']}%) from {rule.effective_from}",
        "approval": {"request": request.id, "maker": analyst.user, "checker": officer.user},
        "before": {"status": before.status, "evidence": [t.evidence for t in before.tests]},
        "after": {"status": after.status, "evidence": [t.evidence for t in after.tests]},
    }
