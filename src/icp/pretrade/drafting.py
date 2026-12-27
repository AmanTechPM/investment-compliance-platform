"""AI-assisted rule drafting, evaluated by behaviour.

A drafter reads one clause from an offering document or policy and proposes a rule, or declines when the clause
cannot be checked on an order before it trades. A draft never takes effect on its own: it is a rule change that a
compliance officer approves, with the clause and the evidence attached.

The evaluation does not compare fields. It builds probe orders around the expected rule's boundary (0.05 percentage
points either side of each limit, on both sides of each effective date, for every fund in and out of scope, inside
and outside each exclusion) and checks that the draft reaches the expected rule's outcome on every probe. A draft
that differs only in form, such as listing every fund instead of "all funds", passes; one that drops an exclusion
fails even though most of its fields match.
"""

from __future__ import annotations

import json
import re
import tomllib
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from importlib import resources
from pathlib import Path
from typing import Any, Protocol

from icp.ai.client import ChatClient, LLMError
from icp.core.approvals import ApprovalQueue, ApprovalRequest
from icp.core.entitlements import PERMISSIONS, Principal, require
from icp.firm.history import PositionBook
from icp.firm.model import AssetClass, Order, ReferenceData, Side
from icp.pretrade.engine import NEW, PreTradeEngine
from icp.pretrade.rules import RULE_TYPES, Rule, RuleBook, RuleError, rule_from_dict
from icp.scenario import Scenario

Body = dict[str, Any]


@dataclass(frozen=True)
class Clause:
    id: str
    document: str
    document_funds: tuple[str, ...]
    document_effective: date
    text: str
    expected: Body | None = None
    manual_control: str = ""


def load_clauses(path: str | Path | None = None) -> list[Clause]:
    if path is None:
        text = resources.files("icp.data").joinpath("mandate_clauses.toml").read_text(encoding="utf-8")
    else:
        text = Path(path).read_text(encoding="utf-8")
    return [
        Clause(
            c["id"],
            c["document"],
            tuple(c["document_funds"]),
            c["document_effective"],
            c["text"],
            c.get("expected"),
            c.get("manual_control", ""),
        )
        for c in tomllib.loads(text)["clause"]
    ]


def to_rule(clause: Clause, body: Body) -> Rule:
    """A drafted body as a rule, with the clause as its citation. Raises ``RuleError`` if it is not valid."""
    raw = {
        k: v for k, v in body.items() if k in ("type", "severity", "params", "funds", "effective_from", "effective_to")
    }
    for key in ("effective_from", "effective_to"):
        value = raw.get(key)
        if isinstance(value, str):
            try:
                raw[key] = date.fromisoformat(value)
            except ValueError:
                raise RuleError(f"{key} is not an ISO date: {value!r}") from None
        elif value is None:
            raw.pop(key, None)
    raw |= {
        "id": f"DRAFT-{clause.id}",
        "name": f"Drafted from clause {clause.id}",
        "source": f"{clause.document}: {clause.text}",
    }
    return rule_from_dict(raw)


class Drafter(Protocol):
    name: str

    def draft(self, clause: Clause, ref: ReferenceData) -> Body | None: ...


# ---------------------------------------------------------------------------------------------- reference drafter
WORD_NUMBERS = {"five": 5, "ten": 10, "fifteen": 15, "twenty": 20, "twenty-five": 25, "thirty": 30, "forty": 40}
FRACTIONS = {"one quarter": 25.0, "one half": 50.0, "half": 50.0}
ASSET_WORDS = {
    "credit default swap": "cds",
    "convertible": "convertible",
    "future": "future",
    "option": "option",
    "depositary receipt": "adr",
}
COUNTRIES = {
    "united kingdom": "GB",
    "united states": "US",
    "india": "IN",
    "france": "FR",
    "germany": "DE",
    "netherlands": "NL",
}
_PCT = re.compile(r"(\d+(?:\.\d+)?)\s*(?:%|per\s?cent\b)", re.IGNORECASE)
_WORD_PCT = re.compile(r"\b(" + "|".join(WORD_NUMBERS) + r")\s+per\s?cent\b", re.IGNORECASE)
_BPS = re.compile(r"(\d+(?:\.\d+)?)\s*basis points", re.IGNORECASE)
_USD = re.compile(r"USD\s*(\d+(?:\.\d+)?)\s*(million|billion)?", re.IGNORECASE)
_FROM = re.compile(r"with effect from (\d{1,2} [A-Za-z]+ \d{4})", re.IGNORECASE)
_UNTIL = re.compile(r"\buntil (\d{1,2} [A-Za-z]+ \d{4})", re.IGNORECASE)
_PROHIBIT = re.compile(r"\b(?:will|may|shall) not (?:trade|enter into|invest in)\b", re.IGNORECASE)


def percentages(text: str) -> list[float]:
    """Every percentage in the text, in order: figures, words, basis points and simple fractions."""
    found = [(m.start(), float(m.group(1))) for m in _PCT.finditer(text)]
    found += [(m.start(), float(WORD_NUMBERS[m.group(1).lower()])) for m in _WORD_PCT.finditer(text)]
    found += [(m.start(), float(m.group(1)) / 100) for m in _BPS.finditer(text)]
    low = text.lower()
    for phrase, value in FRACTIONS.items():
        at = low.find(phrase)
        if at >= 0 and not any(abs(at - p) < 4 for p, _ in found):
            found.append((at, value))
    return [v for _, v in sorted(found)]


def _scope(clause: Clause, ref: ReferenceData) -> list[str]:
    if "all funds" in clause.text.lower():
        return []
    named = [f.id for f in ref.funds.values() if re.search(rf"\b{re.escape(f.name)}\b", clause.text)]
    if named:
        return named
    return [] if set(clause.document_funds) == set(ref.funds) else list(clause.document_funds)


def _date(text: str) -> date:
    return datetime.strptime(text, "%d %B %Y").date()  # noqa: DTZ007 - a calendar date, not a moment


class ReferenceDrafter:
    """A deterministic drafter for the clause patterns in the evaluation set: the baseline a model must match."""

    name = "reference"

    def draft(self, clause: Clause, ref: ReferenceData) -> Body | None:
        text, low = clause.text, clause.text.lower()
        pcts, usd = percentages(text), _USD.search(text)
        assets = [code for word, code in ASSET_WORDS.items() if word in low]
        params: Body
        if "order" in low and "notional" in low and usd:
            scale = {"million": 1e6, "billion": 1e9}.get((usd.group(2) or "").lower(), 1.0)
            rtype, params = "max_order_notional", {"max_usd": float(usd.group(1)) * scale}
        elif "shares outstanding" in low and pcts:
            rtype, params = "ownership_limit", {"max_pct_outstanding": pcts[0]}
        elif "all such holdings" in low and len(pcts) >= 2:
            rtype, params = "aggregate_concentration", {"threshold_pct_nav": pcts[0], "max_aggregate_pct_nav": pcts[1]}
        elif "country" in low and pcts:
            rtype, params = "country_cap", {"max_pct_nav": pcts[0]}
            excluded = [code for name, code in COUNTRIES.items() if re.search(rf"other than (?:the )?{name}", low)]
            if excluded:
                params["exclude"] = excluded
        elif "sector" in low and pcts:
            rtype, params = "sector_cap", {"max_pct_nav": pcts[0]}
        elif pcts and re.search(r"issuer|same body|one company", low):
            rtype, params = "issuer_concentration", {"max_pct_nav": pcts[0]}
        elif assets and _PROHIBIT.search(text):
            rtype, params = "prohibited_asset_class", {"asset_classes": assets}
        else:
            return None
        start, end = _FROM.search(text), _UNTIL.search(text)
        return {
            "type": rtype,
            "severity": "warn" if re.search(r"\b(?:should|alert|notify)\b", low) else "block",
            "params": params,
            "funds": _scope(clause, ref),
            "effective_from": _date(start.group(1)) if start else clause.document_effective,
            "effective_to": _date(end.group(1)) if end else None,
        }


@dataclass
class VariantDrafter:
    """The reference drafter with one systematic mistake, to show the evaluation catches it."""

    name: str
    change: Callable[[Clause, ReferenceData, Body | None], Body | None]
    harmless: bool = False
    base: ReferenceDrafter = field(default_factory=ReferenceDrafter)

    def draft(self, clause: Clause, ref: ReferenceData) -> Body | None:
        body = self.base.draft(clause, ref)
        return self.change(clause, ref, None if body is None else json.loads(json.dumps(body, default=str)))


def _pct_as_fraction(c: Clause, r: ReferenceData, b: Body | None) -> Body | None:
    if b is not None:
        b["params"] = {k: v / 100 if "_pct_" in k else v for k, v in b["params"].items()}
    return b


def _drop_exclusions(c: Clause, r: ReferenceData, b: Body | None) -> Body | None:
    if b is not None:
        b["params"].pop("exclude", None)
    return b


def _document_scope(c: Clause, r: ReferenceData, b: Body | None) -> Body | None:
    if b is not None:
        b["funds"] = list(c.document_funds)
    return b


def _ignore_dates(c: Clause, r: ReferenceData, b: Body | None) -> Body | None:
    if b is not None:
        b["effective_from"], b["effective_to"] = c.document_effective.isoformat(), None
    return b


def _always_block(c: Clause, r: ReferenceData, b: Body | None) -> Body | None:
    if b is not None:
        b["severity"] = "block"
    return b


def _never_decline(c: Clause, r: ReferenceData, b: Body | None) -> Body | None:
    if b is None:
        return {
            "type": "issuer_concentration",
            "severity": "block",
            "params": {"max_pct_nav": 10},
            "funds": list(c.document_funds),
            "effective_from": c.document_effective.isoformat(),
        }
    return b


def _every_fund(c: Clause, r: ReferenceData, b: Body | None) -> Body | None:
    if b is not None and not b["funds"]:
        b["funds"] = sorted(r.funds)
    return b


VARIANTS = (
    VariantDrafter("reads 10% as 0.1%", _pct_as_fraction),
    VariantDrafter("drops exclusions", _drop_exclusions),
    VariantDrafter("uses the document's funds", _document_scope),
    VariantDrafter("ignores effective dates", _ignore_dates),
    VariantDrafter("always blocks", _always_block),
    VariantDrafter("never declines", _never_decline),
    VariantDrafter("lists every fund instead of all funds", _every_fund, harmless=True),
)


# ---------------------------------------------------------------------------------------------- model-backed drafter
SYSTEM_PROMPT = """You turn one clause from a fund's offering document or a firm policy into a pre-trade rule, or say
that it cannot be one. Reply with one JSON object and nothing else.

Rule types and their parameters:
{types}

Conventions:
- Percentages are numbers of percent: 10 means 10%. 750 basis points is 7.5. "One quarter" is 25.
- "severity" is "block" for prohibitions (may not, shall not, will not, must not) and "warn" when the clause only asks
  for an alert or a notification.
- "funds" lists the fund ids the clause applies to; use [] when it applies across all funds.
- "effective_from" is the document's effective date unless the clause gives a start date; "effective_to" is set only
  when the clause gives an end date. Dates are YYYY-MM-DD.
- Country exclusions ("other than the United Kingdom") go in "exclude" as ISO country codes.

Reply {{"rule": {{"type": ..., "severity": ..., "params": {{...}}, "funds": [...], "effective_from": ..., "effective_to": ...}}}}
or, when the clause states a duty, a review, an approval process or an aim with no limit that can be checked on a
single order before it trades, {{"rule": null, "reason": "..."}}."""

DRAFTABLE = (
    "issuer_concentration",
    "aggregate_concentration",
    "ownership_limit",
    "country_cap",
    "sector_cap",
    "prohibited_asset_class",
    "max_order_notional",
)


def _types_text() -> str:
    lines = []
    for name in DRAFTABLE:
        spec = RULE_TYPES[name]
        params = ", ".join(
            [
                *(f"{p} ({t.__name__})" for p, t in spec.params.items()),
                *(f"{p} ({t.__name__}, optional)" for p, t in spec.optional.items()),
            ]
        )
        lines.append(f"- {name}: {spec.description}. Params: {params}")
    lines.append(f"- asset class names: {', '.join(a.value for a in AssetClass)}")
    return "\n".join(lines)


class LLMDrafter:
    def __init__(self, client: ChatClient) -> None:
        self.client = client
        self.name = f"model: {client.name}"
        self.system = SYSTEM_PROMPT.format(types=_types_text())

    def draft(self, clause: Clause, ref: ReferenceData) -> Body | None:
        context = {
            "funds": [{"id": f.id, "name": f.name} for f in ref.funds.values()],
            "document": clause.document,
            "document_funds": list(clause.document_funds),
            "document_effective": clause.document_effective.isoformat(),
            "clause": clause.text,
        }
        reply = self.client.complete_json(self.system, json.dumps(context))
        body = reply.get("rule")
        return body if isinstance(body, dict) else None


# ---------------------------------------------------------------------------------------------- probes
class Probes:
    """Probe orders around a rule's boundary. Each probe is an order and the positions it is checked against."""

    EDGE = 0.05  # percentage points either side of a limit

    def __init__(self, scenario: Scenario) -> None:
        self.sc, self.ref = scenario, scenario.ref
        self.engine = scenario.engine(NEW, RuleBook([]))
        self.days = scenario.history.days
        self._n = 0

    def dates(self, rule: Rule) -> list[date]:
        picks = {self.days[0], self.days[-1]}
        boundaries = [rule.effective_from] + ([rule.effective_to + timedelta(days=1)] if rule.effective_to else [])
        for boundary in boundaries:
            before, after = [d for d in self.days if d < boundary], [d for d in self.days if d >= boundary]
            picks |= {before[-1]} if before else set()
            picks |= {after[0]} if after else set()
        return sorted(picks)

    def order(self, fund: str, inst_id: str, d: date, side: Side, qty: int) -> Order:
        self._n += 1
        return Order(
            f"PRB-{self._n:06d}",
            datetime.combine(d, time(10, 0)),
            d,
            fund,
            self.ref.funds[fund].desks[0],
            "probe",
            inst_id,
            side,
            max(1, qty),
            tag="probe",
        )

    def qty(self, inst_id: str, d: date, usd: float) -> int:
        return max(1, round(usd / self.engine.unit(inst_id, d)))

    def equity(self, issuer_id: str) -> str:
        return self.ref.equity_of(issuer_id).id

    def build(self, rule: Rule) -> list[tuple[Order, PositionBook]]:
        maker = getattr(self, f"_{rule.type}")
        return [probe for d in self.dates(rule) for fund in self.ref.funds for probe in maker(rule, fund, d)]

    def _nav(self, fund: str, pct: float) -> float:
        return self.ref.funds[fund].nav_usd * pct / 100

    def _issuer_concentration(self, rule: Rule, fund: str, d: date) -> list[tuple[Order, PositionBook]]:
        limit, eq = rule.params["max_pct_nav"], self.equity("US40")
        base = PositionBook({(fund, eq): self.qty(eq, d, self._nav(fund, limit - 0.5))})
        above = PositionBook({(fund, eq): self.qty(eq, d, self._nav(fund, limit + 1))})
        return [
            (self.order(fund, eq, d, Side.BUY, self.qty(eq, d, self._nav(fund, 0.5 - self.EDGE))), base),
            (self.order(fund, eq, d, Side.BUY, self.qty(eq, d, self._nav(fund, 0.5 + self.EDGE))), base),
            (self.order(fund, eq, d, Side.SELL, self.qty(eq, d, self._nav(fund, 0.5))), above),
        ]

    def _aggregate_concentration(self, rule: Rule, fund: str, d: date) -> list[tuple[Order, PositionBook]]:
        """Two books: one where a new large holding lands just either side of the cap, and one where a new holding
        just either side of the threshold decides whether it counts towards a cap the book is already close to."""
        t, cap = rule.params["threshold_pct_nav"], rule.params["max_aggregate_pct_nav"]
        names = [self.equity(f"US{40 + i:02d}") for i in range(12)]
        probes = []
        held = int((cap - t - 0.1) // (t + 1)) * (t + 1)
        if held > 0:
            book = self._spread(fund, d, names[: int(held // (t + 1))], held, equities=True)
            new = names[11]
            for edge in (-self.EDGE, self.EDGE):
                probes.append(
                    (self.order(fund, new, d, Side.BUY, self.qty(new, d, self._nav(fund, cap - held + edge))), book)
                )
        near = cap - t + 0.1
        count = max(1, int(near // (t + 1)))
        book = self._spread(fund, d, names[:count], near, equities=True)
        new = names[11]
        for edge in (-self.EDGE, self.EDGE):
            if t + edge > 0:
                probes.append((self.order(fund, new, d, Side.BUY, self.qty(new, d, self._nav(fund, t + edge))), book))
        return probes

    def _spread(self, fund: str, d: date, names: list[str], total_pct: float, equities: bool = False) -> PositionBook:
        """Positions of equal size in ``names`` (issuer ids, or equity ids with ``equities``) adding up to a share of NAV."""
        each = self._nav(fund, total_pct) / len(names)
        ids = names if equities else [self.equity(i) for i in names]
        return PositionBook({(fund, eq): self.qty(eq, d, each) for eq in ids})

    def _group_probes(self, fund: str, d: date, limit: float, issuers: list[str]) -> list[tuple[Order, PositionBook]]:
        book, eq = self._spread(fund, d, issuers[:3], limit - 0.5), self.equity(issuers[3])
        return [
            (self.order(fund, eq, d, Side.BUY, self.qty(eq, d, self._nav(fund, 0.5 - self.EDGE))), book),
            (self.order(fund, eq, d, Side.BUY, self.qty(eq, d, self._nav(fund, 0.5 + self.EDGE))), book),
        ]

    def _distinct(self, candidates: list[str], key: Callable[[str], str]) -> list[str]:
        """Four issuers from ``candidates``, as many as possible with distinct ``key`` values."""
        picked: list[str] = []
        for i in candidates:
            if key(i) not in {key(p) for p in picked}:
                picked.append(i)
        picked += [i for i in candidates if i not in picked]
        return picked[:4]

    def _country_cap(self, rule: Rule, fund: str, d: date) -> list[tuple[Order, PositionBook]]:
        limit, excluded = rule.params["max_pct_nav"], list(rule.params.get("exclude", ()))
        countries = sorted({i.country for i in self.ref.issuers.values()}, key=lambda c: (c != "US", c))
        probes = []
        for country in [next(c for c in countries if c not in excluded), *excluded]:
            members = sorted(i for i, x in self.ref.issuers.items() if x.country == country)
            if len(members) >= 4:
                picked = self._distinct(members, lambda i: self.ref.issuers[i].sector)
                probes += self._group_probes(fund, d, limit, picked)
        return probes

    def _sector_cap(self, rule: Rule, fund: str, d: date) -> list[tuple[Order, PositionBook]]:
        limit = rule.params["max_pct_nav"]
        by_sector: dict[str, list[str]] = {}
        for iid, issuer in sorted(self.ref.issuers.items()):
            by_sector.setdefault(issuer.sector, []).append(iid)
        sector = max(sorted(by_sector), key=lambda s: len({self.ref.issuers[i].country for i in by_sector[s]}))
        picked = self._distinct(by_sector[sector], lambda i: self.ref.issuers[i].country)
        return self._group_probes(fund, d, limit, picked)

    def _prohibited_asset_class(self, rule: Rule, fund: str, d: date) -> list[tuple[Order, PositionBook]]:
        empty, out = PositionBook(), []
        for asset_class in AssetClass:
            inst = next((i for i in self.ref.instruments.values() if i.asset_class is asset_class), None)
            if inst is not None:
                out.append((self.order(fund, inst.id, d, Side.BUY, 1), empty))
        return out

    def _ownership_limit(self, rule: Rule, fund: str, d: date) -> list[tuple[Order, PositionBook]]:
        limit, issuer = rule.params["max_pct_outstanding"], "US41"
        eq, so = self.equity(issuer), self.engine.shares_outstanding(issuer, d)
        other = "GEF" if fund != "GEF" else "QNT"
        book = PositionBook({(other, eq): round(so * (limit - 0.1) / 100)})
        return [
            (self.order(fund, eq, d, Side.BUY, round(so * (0.1 - self.EDGE) / 100)), book),
            (self.order(fund, eq, d, Side.BUY, round(so * (0.1 + self.EDGE) / 100)), book),
        ]

    def _max_order_notional(self, rule: Rule, fund: str, d: date) -> list[tuple[Order, PositionBook]]:
        cap, eq, empty = rule.params["max_usd"], self.equity("US42"), PositionBook()
        return [(self.order(fund, eq, d, Side.BUY, self.qty(eq, d, cap * k)), empty) for k in (0.999, 1.001)]


# ---------------------------------------------------------------------------------------------- evaluation
def _normalise(body: Body | None) -> Any:
    if body is None:
        return None
    params = {
        k: tuple(sorted(v)) if isinstance(v, list | tuple) else float(v) for k, v in body.get("params", {}).items()
    }
    dates = tuple(str(body.get(k)) if body.get(k) is not None else None for k in ("effective_from", "effective_to"))
    return (
        body.get("type"),
        body.get("severity", "block"),
        tuple(sorted(params.items())),
        tuple(sorted(body.get("funds", []))),
        dates,
    )


@dataclass
class ClauseResult:
    clause_id: str
    verdict: str
    exact_match: bool
    probes: int = 0
    mismatches: int = 0
    detail: str = ""


VERDICTS = ("correct", "wrong rule", "invalid rule", "drafted, should decline", "declined, should draft", "error")


@dataclass
class DraftingReport:
    drafter: str
    results: list[ClauseResult]

    def summary(self) -> dict[str, Any]:
        counts = Counter(r.verdict for r in self.results)
        n = len(self.results)
        return {
            "drafter": self.drafter,
            "clauses": n,
            **{v: counts.get(v, 0) for v in VERDICTS},
            "behaviour_correct_pct": round(100 * counts.get("correct", 0) / n, 1) if n else 0.0,
            "exact_match_pct": round(100 * sum(r.exact_match for r in self.results) / n, 1) if n else 0.0,
            "failed_clauses": [r.clause_id for r in self.results if r.verdict != "correct"],
        }


class Evaluator:
    def __init__(self, scenario: Scenario, clauses: list[Clause] | None = None) -> None:
        self.scenario = scenario
        self.clauses = clauses if clauses is not None else load_clauses()
        self.probes = Probes(scenario)
        self._expected: dict[str, tuple[list[tuple[Order, PositionBook]], list[int]]] = {}

    def _engine(self, rule: Rule) -> PreTradeEngine:
        return self.scenario.engine(NEW, RuleBook([rule]))

    def expected(self, clause: Clause) -> tuple[list[tuple[Order, PositionBook]], list[int]]:
        if clause.id not in self._expected:
            assert clause.expected is not None
            rule = to_rule(clause, clause.expected)
            probes = self.probes.build(rule)
            engine = self._engine(rule)
            self._expected[clause.id] = (probes, [engine.check(o, b).outcome for o, b in probes])
        return self._expected[clause.id]

    def judge(self, drafter: Drafter, clause: Clause) -> ClauseResult:
        try:
            body = drafter.draft(clause, self.scenario.ref)
        except LLMError as exc:
            return ClauseResult(clause.id, "error", False, detail=str(exc))
        exact = _normalise(body) == _normalise(clause.expected)
        if clause.expected is None:
            return ClauseResult(clause.id, "correct" if body is None else "drafted, should decline", exact)
        if body is None:
            return ClauseResult(clause.id, "declined, should draft", exact)
        try:
            engine = self._engine(to_rule(clause, body))
        except (RuleError, TypeError, AttributeError) as exc:
            return ClauseResult(clause.id, "invalid rule", exact, detail=str(exc))
        probes, outcomes = self.expected(clause)
        mismatches = sum(engine.check(o, b).outcome != want for (o, b), want in zip(probes, outcomes, strict=True))
        verdict = "correct" if mismatches == 0 else "wrong rule"
        return ClauseResult(clause.id, verdict, exact, len(probes), mismatches)

    def run(self, drafter: Drafter) -> DraftingReport:
        return DraftingReport(drafter.name, [self.judge(drafter, c) for c in self.clauses])


# ---------------------------------------------------------------------------------------------- approval
class RuleChangeQueue:
    """New and changed rules go live only through maker-checker approval, with their evidence attached."""

    KIND = "rules.change"

    def __init__(self, rulebook: RuleBook, approvals: ApprovalQueue) -> None:
        self.rulebook, self.approvals = rulebook, approvals
        self._proposed: dict[str, Rule] = {}
        approvals.on_approved(self.KIND, self._apply)

    def propose(self, rule: Rule, maker: Principal, reason: str, evidence: dict[str, Any]) -> ApprovalRequest:
        require(maker, "rules.propose")
        self._proposed[rule.id] = rule
        payload = {"rule_id": rule.id, "type": rule.type, "params": dict(rule.params), "evidence": evidence}
        return self.approvals.submit(self.KIND, payload, maker, reason, approver_roles=PERMISSIONS["rules.approve"])

    def _apply(self, payload: dict[str, Any]) -> str:
        rule = self._proposed.pop(payload["rule_id"])
        self.rulebook = self.rulebook.with_rule(rule)
        return rule.id
