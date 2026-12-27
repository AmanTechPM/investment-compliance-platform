from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from icp.pretrade.rules import Outcome, RuleBook, RuleError, Severity, rule_from_dict

BASE = {
    "id": "T-1",
    "type": "issuer_concentration",
    "params": {"max_pct_nav": 10},
    "source": "Synthetic test policy",
    "effective_from": date(2026, 1, 1),
}


def test_builtin_rulebook_loads(scenario) -> None:
    book = RuleBook.load()
    assert len(book) == 16
    assert all(len(rule.source) >= 8 for rule in book)
    crd = [r.id for r in book.applicable("CRD", date(2026, 9, 1))]
    assert "CRD-ISSUER-5" in crd and "CRD-ISSUER-7" not in crd
    assert "CRD-ISSUER-5" in [r.id for r in book.applicable("CRD", date(2026, 8, 1), respect_dates=False)]
    changed = book.with_changes("GEF-ISSUER-10", params={"max_pct_nav": 8.0})
    assert changed.get("GEF-ISSUER-10").params["max_pct_nav"] == 8.0 and changed.get("GEF-ISSUER-10").version == 2
    with pytest.raises(KeyError):
        book.get("NOPE")
    assert Outcome.BLOCK.label == "block" and Outcome.REVIEW > Outcome.WARN


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"id": "bad id"}, "invalid rule id"),
        ({"type": "nope"}, "unknown rule type"),
        ({"params": {}}, "missing params"),
        ({"params": {"max_pct_nav": 10, "extra": 1}}, "unknown params"),
        ({"params": {"max_pct_nav": 150}}, "percentage"),
        ({"params": {"max_pct_nav": True}}, "must be a number"),
        ({"source": "short"}, "cite"),
        ({"effective_from": "2026-01-01"}, "dates"),
        ({"effective_to": date(2025, 1, 1)}, "before"),
        ({"severity": "maybe"}, "severity"),
        ({"severity": "warn", "overridable": True}, "overridable"),
        ({"type": "prohibited_asset_class", "params": {"asset_classes": ["crypto"]}}, "asset classes"),
        ({"type": "prohibited_asset_class", "params": {"asset_classes": "cds"}}, "list of strings"),
        (
            {"type": "aggregate_concentration", "params": {"threshold_pct_nav": 40, "max_aggregate_pct_nav": 5}},
            "exceed",
        ),
        ({"type": "max_order_notional", "params": {"max_usd": -1}}, "positive"),
    ],
)
def test_validation_errors(change: dict, message: str) -> None:
    with pytest.raises(RuleError, match=message):
        rule_from_dict({**BASE, **change})


def test_duplicates_unknown_funds_and_files(tmp_path: Path) -> None:
    rule = rule_from_dict(BASE)
    assert rule.severity is Severity.BLOCK and rule.in_force(date(2026, 6, 1)) and rule.covers("ANY")
    with pytest.raises(RuleError, match="duplicate"):
        RuleBook([rule, rule])
    with pytest.raises(RuleError, match="unknown funds"):
        RuleBook([rule_from_dict({**BASE, "funds": ["XYZ"]})]).validate_funds({"GEF"})
    path = tmp_path / "rules.toml"
    path.write_text(
        '[[rule]]\nid = "T-2"\ntype = "restricted_list"\nsource = "Synthetic test policy"\neffective_from = 2026-01-01\n',
        encoding="utf-8",
    )
    assert [r.id for r in RuleBook.load(path)] == ["T-2"]
