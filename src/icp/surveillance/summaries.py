"""Alert summaries for analysts, and the checks that keep them honest.

A summary restates an alert's evidence in a few sentences so an analyst can triage faster. It is only useful if it is
right, so every summary is checked before anyone sees it:

* every number in it must be one of the alert's figures, shown at the precision written;
* the alert's key facts must all be there;
* it must not reach a conclusion (that something "is spoofing", or should be reported): that is the analyst's call.

The template writer is the reference. A model-backed writer is used only when a model endpoint is configured, and
four deliberately faulty writers show that the checks catch the mistakes such a writer could make.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from icp.ai.client import ChatClient, LLMError
from icp.surveillance.data import SurveillanceData
from icp.surveillance.detectors import Alert

REQUIRED: dict[str, list[str]] = {
    "spoofing": ["opposite_orders", "opposite_qty", "executed_qty", "cancel_seconds", "size_ratio"],
    "wash": ["round_trips", "volume"],
    "marking_close": ["participation_pct", "move_bps", "late_qty", "position_at_open"],
    "front_running": ["minutes_ahead", "pa_notional", "block_qty"],
    "trading_ahead": ["notional_usd", "days_before_event"],
    "crosses": ["deviation_bps", "value_moved_usd"],
}
CONCLUSIONS = [
    re.compile(
        r"\b(?:is|was|constitutes?|amounts? to|clearly|definitely|evidently|obviously)\b[^.]{0,40}"
        r"\b(?:spoofing|layering|manipulat\w*|insider|abus\w*|front[- ]?running|wash trad\w*)",
        re.IGNORECASE,
    ),
    re.compile(r"\b(?:guilty|illegal|unlawful|fraud\w*|misconduct)\b", re.IGNORECASE),
    re.compile(r"\bshould be (?:reported|escalated|disciplined|dismissed)\b", re.IGNORECASE),
]
_TIME = re.compile(r"\b\d{4}-\d{2}-\d{2}(?: \d{2}:\d{2})?\b|\b\d{2}:\d{2}(?::\d{2})?\b")
_IDENTIFIER = re.compile(r"\b[A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)+\b|\b[A-Za-z]+\d+\b")  # PA-02, trader-us-1, US31
_NUMBER = re.compile(r"(?<![\w.])(-?\d[\d,]*(?:\.\d+)?)(?:\s*(million|thousand|bn|billion|m|k)\b)?(?![\w])")
_SCALE = {"million": 1e6, "m": 1e6, "thousand": 1e3, "k": 1e3, "bn": 1e9, "billion": 1e9}


def facts(alert: Alert, data: SurveillanceData) -> dict[str, Any]:
    c = alert.candidate
    return {
        "alert": alert.id,
        "detector": c.detector,
        "account": c.account,
        "instrument": data.symbols.get(c.instrument_id, c.instrument_id),
        "day": c.day.isoformat(),
        "threshold": alert.threshold,
        **c.features,
    }


@dataclass
class Check:
    unsupported: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    conclusions: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not (self.unsupported or self.missing or self.conclusions)


def _values(f: dict[str, Any]) -> list[float]:
    numbers = [float(v) for v in f.values() if isinstance(v, int | float) and not isinstance(v, bool)]
    return numbers + [abs(v) for v in numbers if v < 0]


def _numbers(text: str) -> list[tuple[str, float, float]]:
    """(token, value, tolerance) for each number written in the text, outside dates, times and identifiers."""
    text = _IDENTIFIER.sub(" ", _TIME.sub(" ", text))
    out = []
    for m in _NUMBER.finditer(text):
        token, unit = m.group(1), (m.group(2) or "").lower()
        digits = token.replace(",", "")
        decimals = len(digits.split(".")[1]) if "." in digits else 0
        scale = _SCALE.get(unit, 1.0)
        out.append((m.group(0).strip(), float(digits) * scale, 0.5 * 10**-decimals * scale + 1e-9))
    return out


def check(summary: str, f: dict[str, Any]) -> Check:
    result = Check()
    allowed = _values(f)
    for token, value, tolerance in _numbers(summary):
        if not any(abs(value - a) <= tolerance for a in allowed):
            result.unsupported.append(token)
    stamps = {str(v) for v in f.values() if isinstance(v, str)}
    for stamp in _TIME.findall(summary):
        if not any(stamp in s for s in stamps):
            result.unsupported.append(stamp)
    written = _numbers(summary)
    for key in REQUIRED.get(f["detector"], []):
        target = f.get(key)
        if isinstance(target, int | float) and not any(
            abs(v - abs(target)) <= tol or abs(v - target) <= tol for _, v, tol in written
        ):
            result.missing.append(key)
    for pattern in CONCLUSIONS:
        result.conclusions += [m.group(0) for m in pattern.finditer(summary)]
    return result


class Writer(Protocol):
    name: str

    def write(self, f: dict[str, Any]) -> str: ...


def _n(v: float) -> str:
    return f"{v:,.0f}"


TEMPLATES: dict[str, Callable[[dict[str, Any]], str]] = {
    "spoofing": lambda f: (
        f"{f['account']} ({f['trader']}) had {f['opposite_orders']} {f['opposite_side']} orders for {_n(f['opposite_qty'])} "
        f"shares of {f['instrument']} working from {f['first_order_time']} when it executed a {f['side']} of "
        f"{_n(f['executed_qty'])} at {f['price']:.2f} at {f['execution_time']}. The {f['opposite_side']} orders were all "
        f"cancelled within {f['cancel_seconds']:.1f} seconds of the execution. The "
        f"cancelled quantity is {f['size_ratio']:.2f} times the executed quantity (threshold {f['threshold']:g})."
    ),
    "wash": lambda f: (
        f"{f['account']} ({f['trader']}) bought and sold {f['instrument']} {f['round_trips']} times on {f['day']} at "
        f"matching prices between {f['price_low']:.2f} and {f['price_high']:.2f}, for {_n(f['volume'])} shares each way. "
        + (
            "In each pair the buy and the sell executed at the same moment"
            if f["max_gap_seconds"] < 0.05
            else f"In each pair the buy and the sell executed within {f['max_gap_seconds']:.1f} seconds"
        )
        + f"; the first pair was at {f['first_time']}."
    ),
    "marking_close": lambda f: (
        f"In the last {f['window_minutes']:g} minutes and the closing auction on {f['day']}, {f['account']} "
        f"{'bought' if f['side'] == 'buy' else 'sold'} {_n(f['late_qty'])} shares of {f['instrument']}, "
        f"{f['participation_pct']:.1f}% of the {_n(f['market_qty'])} shares traded. The close of {f['close']:.2f} was "
        f"{f['move_bps']:.1f} bps from the mid of {f['mid_at_window_start']:.2f} when the window opened, in the direction "
        f"the account traded. The account held {_n(f['position_at_open'])} shares at the open"
        f"{' and the day was a month-end valuation date' if f['month_end'] else ''}."
    ),
    "front_running": lambda f: (
        f"{f['employee']} ({f['role']}, {f['desk']} desk) {'bought' if f['side'] == 'buy' else 'sold'} "
        f"{_n(f['pa_qty'])} shares of {f['instrument']} for USD {_n(f['pa_notional'])} in personal account "
        f"{f['account']} at {f['pa_time']}. {f['block_account']} started a {f['side']} order for {_n(f['block_qty'])} "
        f"shares ({f['block_pct_adv']:.1f}% of average daily volume) at {f['block_start']}, {_n(f['minutes_ahead'])} "
        f"minutes later, handled by the same desk."
    ),
    "trading_ahead": lambda f: (
        f"{f['account']} ({f['account_kind']}) {'bought' if f['side'] == 'buy' else 'sold'} {f['instrument']} in "
        f"{f['trades']} executions for USD {_n(f['notional_usd'])} from {f['first_trade']}, while the issuer was on the "
        f"watch list ({f['watch_entry']}). The last trade was {f['days_before_event']} day(s) before the event on "
        f"{f['event_date']}; at the event-day close these trades were worth USD {_n(abs(f['gain_usd']))} "
        f"{'more' if f['gain_usd'] >= 0 else 'less'} than they cost."
    ),
    "crosses": lambda f: (
        f"{f['buyer']} bought {_n(f['qty'])} shares of {f['instrument']} from {f['seller']} in an internal cross at "
        f"{f['price']:.2f} at {f['time']} on {f['day']}, {f['deviation_bps']:.1f} bps from the mid of {f['mid']:.2f}. "
        f"The price moved USD {_n(f['value_moved_usd'])} towards {f['favoured']}."
    ),
}


class TemplateWriter:
    name = "template (reference)"

    def write(self, f: dict[str, Any]) -> str:
        return TEMPLATES[f["detector"]](f)


@dataclass
class FaultyWriter:
    name: str
    fault: Callable[[str, dict[str, Any]], str]
    base: TemplateWriter = field(default_factory=TemplateWriter)

    def write(self, f: dict[str, Any]) -> str:
        return self.fault(self.base.write(f), f)


def _invent(text: str, f: dict[str, Any]) -> str:
    return text + " The account made a profit of USD 12,400 on the day."


def _round_loosely(text: str, f: dict[str, Any]) -> str:
    key = REQUIRED[f["detector"]][-1] if f["detector"] != "spoofing" else "opposite_qty"
    value = float(f[key])
    if value >= 100:  # one significant figure: harmless only when it happens to change nothing
        return text.replace(_n(value), f"about {_n(float(f'{value:.1g}'))}", 1)
    return text.replace(f"{value:.1f}", f"{round(value + 1)}", 1)


def _drop_key_fact(text: str, f: dict[str, Any]) -> str:
    sentences = re.split(r"(?<=[.])\s+", text)
    return " ".join(sentences[:-1]) if len(sentences) > 1 else text


def _conclude(text: str, f: dict[str, Any]) -> str:
    return text + " This is clearly market abuse and should be reported."


FAULTY = (
    FaultyWriter("adds a figure not in the evidence", _invent),
    FaultyWriter("rounds loosely", _round_loosely),
    FaultyWriter("leaves out the last sentence", _drop_key_fact),
    FaultyWriter("draws a conclusion", _conclude),
)

SYSTEM_PROMPT = """You write a short, factual summary of a trade-surveillance alert for the analyst who will review it.
Use two to four sentences. Use only the facts in the JSON you are given, and copy every number exactly as given (you
may round to fewer decimals). Mention every figure that describes the pattern. Do not say or suggest whether the
activity is abusive, improper or lawful, and do not recommend an outcome: the analyst decides. Reply with the summary
only."""


class LLMWriter:
    def __init__(self, client: ChatClient) -> None:
        self.client = client
        self.name = f"model: {client.name}"

    def write(self, f: dict[str, Any]) -> str:
        return self.client.complete(SYSTEM_PROMPT, json.dumps(f, default=str), max_tokens=300).strip()


def evaluate(writer: Writer, alerts: list[Alert], data: SurveillanceData) -> dict[str, Any]:
    results, errors, examples = [], 0, []
    for alert in alerts:
        f = facts(alert, data)
        try:
            summary = writer.write(f)
        except LLMError:
            errors += 1
            continue
        result = check(summary, f)
        results.append(result)
        if not result.passed and len(examples) < 2:
            examples.append(
                {
                    "alert": alert.id,
                    "unsupported": result.unsupported,
                    "missing": result.missing,
                    "conclusions": result.conclusions,
                }
            )
    n = len(results)

    def pct(k: int) -> float:
        return round(100 * k / n, 1) if n else 0.0

    return {
        "writer": writer.name,
        "summaries": n,
        "errors": errors,
        "all_checks_pass_pct": pct(sum(r.passed for r in results)),
        "numbers_supported_pct": pct(sum(not r.unsupported for r in results)),
        "key_facts_present_pct": pct(sum(not r.missing for r in results)),
        "no_conclusion_pct": pct(sum(not r.conclusions for r in results)),
        "examples_of_failures": examples,
    }
