"""Rules as code: typed, cited, effective-dated rules loaded from TOML.

A rule is data, not code. Its ``type`` picks an evaluator in ``icp.pretrade.engine``; its ``params`` are checked
against that type's schema when the rulebook loads, so a typo fails the build instead of silently passing orders.
Every rule must cite the obligation it implements (``source``) and say when it is in force.
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from enum import IntEnum, StrEnum
from importlib import resources
from pathlib import Path
from typing import Any

from icp.firm.model import AssetClass


class RuleError(ValueError):
    pass


class Severity(StrEnum):
    BLOCK = "block"
    REVIEW = "review"
    WARN = "warn"


class Outcome(IntEnum):
    PASS = 0
    WARN = 1
    REVIEW = 2
    BLOCK = 3

    @property
    def label(self) -> str:
        return self.name.lower()


SEVERITY_OUTCOME = {Severity.BLOCK: Outcome.BLOCK, Severity.REVIEW: Outcome.REVIEW, Severity.WARN: Outcome.WARN}


@dataclass(frozen=True)
class RuleType:
    description: str
    params: Mapping[str, type] = field(default_factory=dict)
    optional: Mapping[str, type] = field(default_factory=dict)


RULE_TYPES: dict[str, RuleType] = {
    "restricted_list": RuleType("Block any instrument of an issuer on the restricted list"),
    "grey_list": RuleType("Hold orders in grey-list issuers for compliance review, without saying why"),
    "issuer_concentration": RuleType("Gross exposure to one issuer, as % of fund NAV", {"max_pct_nav": float}),
    "aggregate_concentration": RuleType(
        "Issuers above a threshold may not together exceed a cap (the UCITS 5/10/40 pattern)",
        {"threshold_pct_nav": float, "max_aggregate_pct_nav": float},
    ),
    "ownership_limit": RuleType(
        "Firm-wide long share-equivalents, as % of shares outstanding", {"max_pct_outstanding": float}
    ),
    "country_cap": RuleType("Gross exposure to one country, as % of NAV", {"max_pct_nav": float}, {"exclude": list}),
    "sector_cap": RuleType("Gross exposure to one sector, as % of NAV", {"max_pct_nav": float}),
    "prohibited_asset_class": RuleType("Asset classes the fund may not trade", {"asset_classes": list}),
    "short_locate": RuleType("A short sale needs a locate for the full quantity, net of today's earlier shorts"),
    "max_order_notional": RuleType("Largest single order, in USD notional", {"max_usd": float}),
    "disclosure_headroom": RuleType("Warn before a disclosure threshold; block a legal holding limit (project 2)"),
    "position_limit": RuleType("Futures position limits on aggregated accounts (project 2)"),
}

_ID = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{2,48}$")


@dataclass(frozen=True)
class Rule:
    id: str
    name: str
    type: str
    severity: Severity
    params: Mapping[str, Any]
    source: str
    effective_from: date
    effective_to: date | None = None
    funds: tuple[str, ...] = ()
    overridable: bool = False
    owner: str = "Compliance"
    version: int = 1

    def in_force(self, d: date) -> bool:
        return self.effective_from <= d and (self.effective_to is None or d <= self.effective_to)

    def covers(self, fund_id: str) -> bool:
        return not self.funds or fund_id in self.funds


def _as_number(value: Any, name: str, rule_id: str) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise RuleError(f"{rule_id}: {name} must be a number")
    return float(value)


def rule_from_dict(raw: Mapping[str, Any]) -> Rule:
    rule_id = str(raw.get("id", ""))
    if not _ID.match(rule_id):
        raise RuleError(f"invalid rule id {rule_id!r}")
    rtype = raw.get("type")
    if rtype not in RULE_TYPES:
        raise RuleError(f"{rule_id}: unknown rule type {rtype!r}")
    spec = RULE_TYPES[rtype]
    params = dict(raw.get("params", {}))
    unknown = set(params) - set(spec.params) - set(spec.optional)
    missing = set(spec.params) - set(params)
    if unknown or missing:
        raise RuleError(f"{rule_id}: unknown params {sorted(unknown)}, missing params {sorted(missing)}")
    for name, kind in {**spec.params, **spec.optional}.items():
        if name not in params:
            continue
        if kind is float:
            value = _as_number(params[name], name, rule_id)
            if name.endswith("_pct_nav") or name.endswith("_pct_outstanding"):
                if not 0 < value <= 100:
                    raise RuleError(f"{rule_id}: {name} must be a percentage in (0, 100]")
            elif value <= 0:
                raise RuleError(f"{rule_id}: {name} must be positive")
            params[name] = value
        elif kind is list:
            if not isinstance(params[name], list) or not all(isinstance(x, str) for x in params[name]):
                raise RuleError(f"{rule_id}: {name} must be a list of strings")
            params[name] = tuple(params[name])
    if rtype == "prohibited_asset_class":
        valid = {a.value for a in AssetClass}
        bad = [a for a in params["asset_classes"] if a not in valid]
        if bad or not params["asset_classes"]:
            raise RuleError(f"{rule_id}: asset classes must be a non-empty subset of {sorted(valid)}")
    if rtype == "aggregate_concentration" and params["threshold_pct_nav"] >= params["max_aggregate_pct_nav"]:
        raise RuleError(f"{rule_id}: the aggregate cap must exceed the per-issuer threshold")
    try:
        severity = Severity(raw.get("severity", "block"))
    except ValueError:
        raise RuleError(f"{rule_id}: unknown severity {raw.get('severity')!r}") from None
    source = str(raw.get("source", "")).strip()
    if len(source) < 8:
        raise RuleError(f"{rule_id}: every rule must cite the obligation it implements (source)")
    start, end = raw.get("effective_from"), raw.get("effective_to")
    if not isinstance(start, date) or (end is not None and not isinstance(end, date)):
        raise RuleError(f"{rule_id}: effective dates must be dates")
    if end is not None and end < start:
        raise RuleError(f"{rule_id}: effective_to is before effective_from")
    if raw.get("overridable") and severity is not Severity.BLOCK:
        raise RuleError(f"{rule_id}: only blocking rules can be overridable")
    return Rule(
        id=rule_id,
        name=str(raw.get("name", rule_id)),
        type=rtype,
        severity=severity,
        params=params,
        source=source,
        effective_from=start,
        effective_to=end,
        funds=tuple(raw.get("funds", ())),
        overridable=bool(raw.get("overridable", False)),
        owner=str(raw.get("owner", "Compliance")),
        version=int(raw.get("version", 1)),
    )


class RuleBook:
    def __init__(self, rules: Sequence[Rule]) -> None:
        ids = [r.id for r in rules]
        duplicates = sorted({i for i in ids if ids.count(i) > 1})
        if duplicates:
            raise RuleError(f"duplicate rule ids: {duplicates}")
        self._rules = list(rules)

    @classmethod
    def load(cls, path: str | Path | None = None) -> RuleBook:
        if path is None:
            text = resources.files("icp.data").joinpath("rulebook.toml").read_text(encoding="utf-8")
        else:
            text = Path(path).read_text(encoding="utf-8")
        data = tomllib.loads(text)
        return cls([rule_from_dict(raw) for raw in data.get("rule", [])])

    def validate_funds(self, fund_ids: set[str]) -> None:
        for rule in self._rules:
            unknown = set(rule.funds) - fund_ids
            if unknown:
                raise RuleError(f"{rule.id}: unknown funds {sorted(unknown)}")

    def applicable(self, fund_id: str, d: date, respect_dates: bool = True) -> list[Rule]:
        return [r for r in self._rules if r.covers(fund_id) and (not respect_dates or r.in_force(d))]

    def get(self, rule_id: str) -> Rule:
        for rule in self._rules:
            if rule.id == rule_id:
                return rule
        raise KeyError(rule_id)

    def with_changes(self, rule_id: str, **changes: Any) -> RuleBook:
        """A copy with one rule changed (a proposed rule change, for backtesting)."""
        rule = self.get(rule_id)
        if "params" in changes:
            changes["params"] = {**rule.params, **changes["params"]}
        new = replace(rule, **changes, version=rule.version + 1)
        return RuleBook([new if r.id == rule_id else r for r in self._rules])

    def with_rule(self, rule: Rule) -> RuleBook:
        return RuleBook([*self._rules, rule])

    def __iter__(self) -> Iterator[Rule]:
        return iter(self._rules)

    def __len__(self) -> int:
        return len(self._rules)
