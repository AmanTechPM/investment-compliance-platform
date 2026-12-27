"""Extraction: what kind of document an item is, the dates it sets, where it applies and what it is about.

The reference extractor reads the source and title for the document type, cue phrases for dates ("compliance is
required from", "exemption ... until", "implement ... by" for a compliance date; "takes effect", "applies from",
"effective", "from" for an effective date; "due by" and "follows on" are skipped), the source or the regulator named
in the text for the jurisdiction, and a small topic vocabulary. Two variants show which parts matter: one takes the
first date in the text as the effective date, one reads topics from the title only.

A model-backed extractor fills the same fields. Its answer is grounded before anything uses it: a date must be
written in the item, a document type, jurisdiction and topic must come from the vocabulary, and anything that fails is
dropped and the item flagged for a person to triage. An ungrounded answer never sets a date on its own.
"""

from __future__ import annotations

import calendar
import json
import re
from dataclasses import dataclass, replace
from datetime import date
from typing import Any, Protocol

from icp.ai.client import ChatClient, LLMError
from icp.radar.corpus import DOC_TYPES, Item

TOPICS: dict[str, re.Pattern[str]] = {
    name: re.compile(pattern, re.IGNORECASE)
    for name, pattern in {
        "beneficial-ownership": r"\bschedules? 13[dg]\b|\bbeneficial ownership\b",
        "short-position-reporting": r"\bform sho\b|\brule 13f-2\b",
        "short-selling": r"\bshort selling\b|\bnet short positions?\b|\bshort position disclosure\b",
        "13f": r"\bform 13f\b",
        "transaction-reporting": r"\btransaction reporting\b",
        "settlement": r"\bsettlement cycle\b",
        "treasury-clearing": r"\bclearing\b[^.]*\btreasury\b|\btreasury clearing\b",
        "operational-resilience": r"\boperational resilience\b|\bict risk\b",
        "surveillance-testing": r"\bcalibration\b|\btest(?:s|ing)?\b[^.]*\bsurveillance\b",
        "front-running": r"\bfront-running\b",
        "ownership-limits": r"\bownership limit\b|\blimit on ownership\b",
        "holding-period": r"\bholding period\b",
    }.items()
}
JURISDICTIONS = ("US", "UK", "EU", "IN", "firm", "ZZ")
SOURCE_JURISDICTION = {"SEC": "US", "FCA": "UK", "UK Government": "UK", "EU": "EU", "firm": "firm"}
TEXT_JURISDICTION = (
    (re.compile(r"\bSEC\b"), "US"),
    (re.compile(r"\bFCA\b"), "UK"),
    (re.compile(r"\bESMA\b|\bEuropean Commission\b"), "EU"),
    (re.compile(r"\bjurisdiction ZZ\b"), "ZZ"),
)
_MONTHS = {name: number for number, name in enumerate(calendar.month_name) if name}
DATE = re.compile(r"\b(\d{1,2}) (" + "|".join(_MONTHS) + r") (\d{4})\b")
COMPLIANCE_CUE = re.compile(
    r"\bcompliance\b[^.]*\b(?:required|dates?)\b|\bexemption\b[^.]*\buntil\b|\bimplement\b[^.]*\bby\b", re.IGNORECASE
)
SKIP_CUE = re.compile(r"\bdue\b|\bfollows on\b", re.IGNORECASE)
EFFECTIVE_CUE = re.compile(r"\btakes? effect\b|\beffective\b|\bappl(?:y|ies) from\b|\bfrom\b", re.IGNORECASE)
_SENTENCE = re.compile(r"(?<=\.)\s+")


@dataclass(frozen=True)
class Extraction:
    doc_type: str
    effective: date | None
    compliance: date | None
    jurisdiction: str
    topics: tuple[str, ...]
    flags: tuple[str, ...] = ()


class Extractor(Protocol):
    name: str

    def extract(self, item: Item) -> Extraction: ...


def dates_in(text: str) -> list[tuple[int, int, date]]:
    """Every "2 January 2028" style date in the text, with its position."""
    return [(m.start(), m.end(), date(int(m[3]), _MONTHS[m[2]], int(m[1]))) for m in DATE.finditer(text)]


def topics_of(text: str) -> tuple[str, ...]:
    return tuple(sorted(name for name, pattern in TOPICS.items() if pattern.search(text)))


def doc_type_of(item: Item) -> str:
    title = item.title
    if item.source == "firm":
        return "internal policy"
    if "news" in item.source:
        return "news"
    rules = (
        ("speech", r"(?i:\b(?:speech|keynote|remarks)\b)"),
        ("consultation", r"\bCP\d{2}/\d+"),
        ("policy statement", r"\bPS\d{2}/\d+"),
        ("supervisory newsletter", r"\bMarket Watch\b"),
        ("exemptive relief", r"(?i:\bexemption\b)"),
        ("legislation", r"\bRegulation \((?:EU|EC)\)|(?i:\bstatutory instrument\b)|\bAct\b"),
        ("final rule", r"(?i:\b(?:adopts?|amends?|shortens?|extends?)\b)"),
    )
    return next((kind for kind, pattern in rules if re.search(pattern, title)), "unknown")


def jurisdiction_of(item: Item) -> str:
    if item.source in SOURCE_JURISDICTION:
        return SOURCE_JURISDICTION[item.source]
    return next((j for pattern, j in TEXT_JURISDICTION if pattern.search(item.text)), "")


def dates_of(text: str) -> tuple[date | None, date | None]:
    """(effective, compliance): the first date each cue phrase introduces, sentence by sentence."""
    effective = compliance = None
    for sentence in _SENTENCE.split(text):
        start = 0
        for begin, end, d in dates_in(sentence):
            lead, start = sentence[start:begin], end
            if COMPLIANCE_CUE.search(lead):
                compliance = compliance or d
            elif SKIP_CUE.search(lead):
                continue
            elif EFFECTIVE_CUE.search(lead):
                effective = effective or d
    return effective, compliance


class ReferenceExtractor:
    name = "reference"

    def extract(self, item: Item) -> Extraction:
        effective, compliance = dates_of(item.text)
        return Extraction(
            doc_type_of(item), effective, compliance, jurisdiction_of(item), topics_of(f"{item.title}. {item.text}")
        )


class FirstDateExtractor(ReferenceExtractor):
    name = "first date in the text taken as the effective date"

    def extract(self, item: Item) -> Extraction:
        found = dates_in(item.text)
        return replace(super().extract(item), effective=found[0][2] if found else None, compliance=None)


class TitleOnlyExtractor(ReferenceExtractor):
    name = "topics read from the title only"

    def extract(self, item: Item) -> Extraction:
        return replace(super().extract(item), topics=topics_of(item.title))


VARIANTS: tuple[Extractor, ...] = (FirstDateExtractor(), TitleOnlyExtractor())

SYSTEM_PROMPT = """You triage regulatory publications for the compliance team of an investment manager.
Read one publication and reply with one JSON object and nothing else, with these keys:
"doc_type": one of {doc_types};
"effective": the date the change takes effect, as YYYY-MM-DD, or null;
"compliance": the date by which firms must comply, if the text gives one, as YYYY-MM-DD, or null;
"jurisdiction": one of {jurisdictions}, or "" if none applies;
"topics": a list whose items are taken from {topics}.
Use only dates written in the text. Leave a field empty rather than guess."""


def ground(item: Item, reply: dict[str, Any]) -> Extraction:
    """Keep only what the item supports; say what was dropped."""
    flags: list[str] = []
    doc_type = reply.get("doc_type")
    if doc_type not in DOC_TYPES:
        flags.append(f"document type {doc_type!r} is not in the vocabulary")
        doc_type = "unknown"
    written = {d for _, _, d in dates_in(f"{item.title}. {item.text}")}
    found: dict[str, date | None] = {}
    for key in ("effective", "compliance"):
        value, found[key] = reply.get(key), None
        if value in (None, ""):
            continue
        try:
            d = date.fromisoformat(str(value))
        except ValueError:
            flags.append(f"{key} {value!r} is not a date")
            continue
        if d in written:
            found[key] = d
        else:
            flags.append(f"{key} {d} does not appear in the text")
    jurisdiction = reply.get("jurisdiction") or ""
    if jurisdiction not in (*JURISDICTIONS, ""):
        flags.append(f"jurisdiction {jurisdiction!r} is not in the vocabulary")
        jurisdiction = ""
    raw = reply.get("topics")
    topics = [str(t) for t in raw] if isinstance(raw, list) else []
    unknown = sorted({t for t in topics if t not in TOPICS})
    if unknown:
        flags.append(f"topics not in the vocabulary: {', '.join(unknown)}")
    known = tuple(sorted({t for t in topics if t in TOPICS}))
    return Extraction(str(doc_type), found["effective"], found["compliance"], str(jurisdiction), known, tuple(flags))


class LLMExtractor:
    def __init__(self, client: ChatClient) -> None:
        self.client = client
        self.name = f"model: {client.name}"
        self.system = SYSTEM_PROMPT.format(
            doc_types=json.dumps(list(DOC_TYPES)), jurisdictions=json.dumps(list(JURISDICTIONS)),
            topics=json.dumps(list(TOPICS)),
        )  # fmt: skip

    def extract(self, item: Item) -> Extraction:
        payload = {
            "source": item.source,
            "published": item.published.isoformat(),
            "title": item.title,
            "text": item.text,
        }
        try:
            reply = self.client.complete_json(self.system, json.dumps(payload))
        except LLMError as exc:
            return Extraction("unknown", None, None, "", (), (f"model error: {exc}",))
        return ground(item, reply)
