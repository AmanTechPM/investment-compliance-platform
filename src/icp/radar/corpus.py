"""The radar's corpus: publications that arrived in the regulatory inbox, each with the triage a reviewer signed off.

Items marked ``synthetic = false`` summarise real publications in our own words and link to the source. The rest are
invented: internal decisions of the synthetic firm, a synthetic jurisdiction "ZZ", a news echo and a conference
speech. Statuses are as of ``AS_OF``. Not legal advice.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from datetime import date
from importlib import resources
from pathlib import Path
from typing import Any

AS_OF = date(2026, 12, 22)

DOC_TYPES = (
    "final rule",
    "exemptive relief",
    "policy statement",
    "consultation",
    "legislation",
    "supervisory newsletter",
    "internal policy",
    "news",
    "speech",
)
APPLICABILITY = ("applicable", "not applicable", "monitor", "review")
STATUSES = ("ready", "assessed", "open", "routed", "not applicable", "monitor", "review")


@dataclass(frozen=True)
class Expected:
    doc_type: str
    effective: date | None
    compliance: date | None
    applicable: str
    controls: tuple[str, ...]
    thread: str
    status: str


@dataclass(frozen=True)
class Item:
    id: str
    source: str
    published: date
    title: str
    url: str
    synthetic: bool
    text: str
    expected: Expected


def _expected(item_id: str, raw: dict[str, Any]) -> Expected:
    return Expected(
        raw["doc_type"],
        raw.get("effective"),
        raw.get("compliance"),
        raw["applicable"],
        tuple(sorted(raw.get("controls", ()))),
        raw.get("thread", item_id),
        raw["status"],
    )


def load_items(path: str | Path | None = None) -> list[Item]:
    if path is None:
        text = resources.files("icp.data").joinpath("regulatory_items.toml").read_text(encoding="utf-8")
    else:
        text = Path(path).read_text(encoding="utf-8")
    items = [
        Item(
            raw["id"],
            raw["source"],
            raw["published"],
            raw["title"],
            raw["url"],
            raw["synthetic"],
            raw["text"],
            _expected(raw["id"], raw["expected"]),
        )
        for raw in tomllib.loads(text)["item"]
    ]
    return sorted(items, key=lambda i: (i.published, i.id))
