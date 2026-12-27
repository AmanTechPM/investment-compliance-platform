"""Six detectors, each split into candidates and a calibration.

A detector turns the data into candidates: every place the pattern could be, with the features that describe it and
the events behind it. The calibration then decides which candidates become alerts. Keeping the two apart is what lets
the harness sweep a threshold, look just below it, and tune all detectors together under the team's capacity.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from icp.surveillance.data import Execution, OrderEvent, SurveillanceData

DEFAULTS: dict[str, dict[str, float]] = {
    "spoofing": {"min_size_ratio": 5.0, "min_layers": 2, "max_cancel_seconds": 10.0},
    "wash": {"min_round_trips": 2, "max_gap_seconds": 60.0, "max_price_bps": 2.0},
    "marking_close": {"min_participation_pct": 20.0, "min_move_bps": 10.0, "window_minutes": 10},
    "front_running": {"max_minutes_ahead": 60.0, "min_block_adv_pct": 10.0},
    "trading_ahead": {"min_notional_usd": 1_000_000.0, "min_pa_notional_usd": 10_000.0},
    "crosses": {"min_deviation_bps": 10.0},
}
# The parameter each detector's main threshold is, and whether a higher score is more suspicious.
PRIMARY: dict[str, tuple[str, str]] = {
    "spoofing": ("min_size_ratio", "higher"),
    "wash": ("min_round_trips", "higher"),
    "marking_close": ("min_participation_pct", "higher"),
    "front_running": ("max_minutes_ahead", "lower"),
    "trading_ahead": ("min_notional_usd", "higher"),
    "crosses": ("min_deviation_bps", "higher"),
}
DESCRIPTIONS = {
    "spoofing": "orders on one side cancelled within seconds of a smaller execution on the other (layering)",
    "wash": "an account buying and selling the same instrument at the same price within seconds, repeatedly",
    "marking_close": "a large share of the closing volume, with the close moving the way the account traded",
    "front_running": "an employee's own trade ahead of a block order by their desk, in the same direction",
    "trading_ahead": "trading in a watch-list issuer before the event, in the direction the price then moved",
    "crosses": "an internal cross between two funds away from the market mid, favouring one of them",
}
Calibration = dict[str, dict[str, float]]


def calibration(**overrides: dict[str, float]) -> Calibration:
    out = {k: dict(v) for k, v in DEFAULTS.items()}
    for detector, params in overrides.items():
        out[detector].update(params)
    return out


@dataclass(frozen=True)
class Candidate:
    detector: str
    account: str
    instrument_id: str
    day: date
    score: float
    features: dict[str, Any]
    event_ids: frozenset[str]


@dataclass(frozen=True)
class Alert:
    id: str
    candidate: Candidate
    threshold: float

    @property
    def detector(self) -> str:
        return self.candidate.detector

    @property
    def event_ids(self) -> frozenset[str]:
        return self.candidate.event_ids


def fires(c: Candidate, params: dict[str, float]) -> bool:
    name, direction = PRIMARY[c.detector]
    if c.detector == "trading_ahead" and c.features["account_kind"] == "personal account":
        return c.score >= params["min_pa_notional_usd"]
    return c.score >= params[name] if direction == "higher" else c.score <= params[name]


# ---------------------------------------------------------------------------------------------- detectors
def spoofing(data: SurveillanceData, p: dict[str, float]) -> list[Candidate]:
    out = []
    executions = data.executions_by_group()
    for key, events in data.orders_by_group().items():
        fills = [x for x in executions.get(key, []) if x.liquidity in ("passive", "aggressive")]
        if not fills:
            continue
        news: dict[str, OrderEvent] = {}
        cancels: dict[str, OrderEvent] = {}
        for e in events:
            (news if e.kind == "new" else cancels)[e.order_id] = e
        for x in fills:
            opposite = "buy" if x.side == "sell" else "sell"
            layered = [
                (news[oid], c)
                for oid, c in cancels.items()
                if oid in news
                and news[oid].side == opposite
                and news[oid].ts <= x.ts
                and 0 <= (c.ts - x.ts).total_seconds() <= p["max_cancel_seconds"]
            ]
            if len(layered) < p["min_layers"]:
                continue
            cancelled = sum(c.quantity for _, c in layered)
            slowest = max((c.ts - x.ts).total_seconds() for _, c in layered)
            out.append(
                Candidate(
                    "spoofing",
                    x.account,
                    x.instrument_id,
                    x.day,
                    round(cancelled / x.quantity, 3),
                    {
                        "trader": x.trader,
                        "side": x.side,
                        "executed_qty": x.quantity,
                        "price": x.price,
                        "execution_time": x.ts.strftime("%H:%M:%S"),
                        "opposite_side": opposite,
                        "opposite_orders": len(layered),
                        "opposite_qty": cancelled,
                        "size_ratio": round(cancelled / x.quantity, 2),
                        "cancel_seconds": round(slowest, 1),
                        "first_order_time": min(n.ts for n, _ in layered).strftime("%H:%M:%S"),
                    },
                    frozenset([x.id, *(n.id for n, _ in layered), *(c.id for _, c in layered)]),
                )
            )
    return out


def wash(data: SurveillanceData, p: dict[str, float]) -> list[Candidate]:
    out = []
    for (account, inst, d), execs in data.executions_by_group().items():
        buys = [x for x in execs if x.side == "buy" and x.liquidity in ("passive", "aggressive")]
        sells = [x for x in execs if x.side == "sell" and x.liquidity in ("passive", "aggressive")]
        used: set[str] = set()
        pairs: list[tuple[Execution, Execution]] = []
        for b in buys:
            for s in sells:
                if s.id in used or abs((s.ts - b.ts).total_seconds()) > p["max_gap_seconds"]:
                    continue
                if (
                    abs(s.price - b.price) / b.price * 1e4 <= p["max_price_bps"]
                    and abs(s.quantity - b.quantity) <= 0.1 * b.quantity
                ):
                    used.add(s.id)
                    pairs.append((b, s))
                    break
        if pairs:
            out.append(
                Candidate(
                    "wash",
                    account,
                    inst,
                    d,
                    float(len(pairs)),
                    {
                        "trader": pairs[0][0].trader,
                        "round_trips": len(pairs),
                        "volume": sum(b.quantity for b, _ in pairs),
                        "price_low": min(b.price for b, _ in pairs),
                        "price_high": max(b.price for b, _ in pairs),
                        "max_gap_seconds": round(max(abs((s.ts - b.ts).total_seconds()) for b, s in pairs), 1),
                        "first_time": min(b.ts for b, _ in pairs).strftime("%H:%M:%S"),
                    },
                    frozenset(x.id for pair in pairs for x in pair),
                )
            )
    return out


def marking_close(data: SurveillanceData, p: dict[str, float]) -> list[Candidate]:
    out = []
    window = int(p["window_minutes"])
    for (account, inst, d), execs in data.executions_by_group().items():
        bars = data.bars.get((inst, d), [])
        if not bars or (inst, d) not in data.auctions:
            continue
        close_ts = bars[0].ts + timedelta(minutes=390)
        start = close_ts - timedelta(minutes=window)
        late = [x for x in execs if x.ts >= start and x.liquidity in ("passive", "aggressive", "auction")]
        window_bars = [b for b in bars if b.ts >= start]
        if not late or len(window_bars) < window:  # no late trading, or market data missing: cannot assess
            continue
        close, auction = data.auctions[(inst, d)]
        market = sum(b.volume for b in window_bars) + auction
        net = sum(x.quantity if x.side == "buy" else -x.quantity for x in late)
        if net == 0:
            continue
        sign = 1 if net > 0 else -1
        start_mid = window_bars[0].mid
        move = (close - start_mid) / start_mid * 1e4 * sign
        if move < p["min_move_bps"]:
            continue
        firm = sum(x.quantity for x in late)
        position = data.positions.get((account, d), {}).get(inst, 0)
        out.append(
            Candidate(
                "marking_close",
                account,
                inst,
                d,
                round(firm / market * 100, 2),
                {
                    "trader": late[0].trader,
                    "side": "buy" if sign > 0 else "sell",
                    "late_qty": firm,
                    "market_qty": market,
                    "participation_pct": round(firm / market * 100, 1),
                    "move_bps": round(move, 1),
                    "close": close,
                    "mid_at_window_start": round(start_mid, 2),
                    "window_minutes": window,
                    "position_at_open": position,
                    "month_end": d.month != (d + timedelta(days=1)).month or d == max(data.days),
                },
                frozenset(x.id for x in late),
            )
        )
    return out


def _daily_volume(data: SurveillanceData) -> dict[str, float]:
    totals: dict[str, list[int]] = defaultdict(list)
    for (inst, d), bars in data.bars.items():
        totals[inst].append(sum(b.volume for b in bars) + data.auctions.get((inst, d), (0.0, 0))[1])
    return {inst: sum(v) / len(v) for inst, v in totals.items() if v}


def front_running(data: SurveillanceData, p: dict[str, float]) -> list[Candidate]:
    adv = _daily_volume(data)
    blocks: dict[str, list[OrderEvent]] = defaultdict(list)
    for e in data.orders:
        if e.kind == "new" and e.order_type == "limit" and not e.account.startswith("PA-"):
            blocks[e.parent_id].append(e)
    pa_by_inst: dict[str, list[Execution]] = defaultdict(list)
    for x in data.pa_trades:
        pa_by_inst[x.instrument_id].append(x)
    out = []
    for children in blocks.values():
        first, total = min(children, key=lambda e: e.ts), sum(e.quantity for e in children)
        if len({e.side for e in children}) > 1 or total < p["min_block_adv_pct"] / 100 * adv.get(
            first.instrument_id, 1e18
        ):
            continue
        for x in pa_by_inst.get(first.instrument_id, []):
            employee = data.employees.get(x.trader)
            minutes = (first.ts - x.ts).total_seconds() / 60
            if (
                employee is None
                or employee.desk != first.desk
                or x.side != first.side
                or not 0 < minutes <= 7 * 24 * 60
            ):
                continue
            out.append(
                Candidate(
                    "front_running",
                    x.account,
                    x.instrument_id,
                    x.day,
                    round(minutes, 1),
                    {
                        "employee": employee.id,
                        "role": employee.role,
                        "desk": employee.desk,
                        "side": x.side,
                        "pa_qty": x.quantity,
                        "pa_price": x.price,
                        "pa_notional": round(x.notional),
                        "pa_time": x.ts.strftime("%Y-%m-%d %H:%M"),
                        "minutes_ahead": round(minutes),
                        "block_account": first.account,
                        "block_qty": total,
                        "block_pct_adv": round(total / adv[first.instrument_id] * 100, 1),
                        "block_start": first.ts.strftime("%Y-%m-%d %H:%M"),
                    },
                    frozenset([x.id, first.id]),
                )
            )
    return out


def trading_ahead(data: SurveillanceData, p: dict[str, float]) -> list[Candidate]:
    out = []
    inst_of = {issuer: inst for inst, issuer in data.issuer_of.items()}
    for entry in data.watch:
        inst = inst_of.get(entry.issuer_id)
        if inst is None or entry.event_date is None or not entry.event_direction:
            continue
        aligned = "buy" if entry.event_direction > 0 else "sell"
        event_close = data.auctions.get((inst, entry.event_date), (0.0, 0))[0]
        trades: dict[str, list[Execution]] = defaultdict(list)
        for x in [*data.executions, *data.pa_trades]:
            if (
                x.instrument_id == inst
                and entry.added <= x.day < entry.event_date
                and x.side == aligned
                and x.liquidity != "cross"
            ):
                trades[x.account].append(x)
        for account, xs in trades.items():
            notional = sum(x.notional for x in xs)
            gain = sum(x.quantity * (event_close - x.price) * entry.event_direction for x in xs) if event_close else 0.0
            kind = "personal account" if account.startswith("PA-") else "fund"
            out.append(
                Candidate(
                    "trading_ahead",
                    account,
                    inst,
                    min(x.day for x in xs),
                    round(notional, 2),
                    {
                        "account_kind": kind,
                        "trader": xs[0].trader,
                        "watch_entry": entry.id,
                        "side": aligned,
                        "notional_usd": round(notional),
                        "trades": len(xs),
                        "first_trade": min(x.day for x in xs).isoformat(),
                        "event_date": entry.event_date.isoformat(),
                        "days_before_event": (entry.event_date - max(x.day for x in xs)).days,
                        "gain_usd": round(gain),
                    },
                    frozenset(x.id for x in xs),
                )
            )
    return out


def crosses(data: SurveillanceData, p: dict[str, float]) -> list[Candidate]:
    legs: dict[str, list[Execution]] = defaultdict(list)
    for x in data.executions:
        if x.liquidity == "cross":
            legs[x.parent_id].append(x)
    out = []
    for pair in legs.values():
        buy = next((x for x in pair if x.side == "buy"), None)
        bar = data.bar_at(buy.instrument_id, buy.ts) if buy else None
        if buy is None or bar is None:  # without market data the price cannot be checked
            continue
        deviation = (buy.price - bar.mid) / bar.mid * 1e4
        favoured = buy.counterparty if deviation > 0 else buy.account
        out.append(
            Candidate(
                "crosses",
                buy.account,
                buy.instrument_id,
                buy.day,
                round(abs(deviation), 2),
                {
                    "buyer": buy.account,
                    "seller": buy.counterparty,
                    "qty": buy.quantity,
                    "price": buy.price,
                    "mid": round(bar.mid, 4),
                    "deviation_bps": round(deviation, 1),
                    "favoured": favoured,
                    "value_moved_usd": round(abs(buy.price - bar.mid) * buy.quantity),
                    "time": buy.ts.strftime("%H:%M:%S"),
                },
                frozenset(x.id for x in pair),
            )
        )
    return out


DETECTORS: dict[str, Callable[[SurveillanceData, dict[str, float]], list[Candidate]]] = {
    "spoofing": spoofing,
    "wash": wash,
    "marking_close": marking_close,
    "front_running": front_running,
    "trading_ahead": trading_ahead,
    "crosses": crosses,
}


@dataclass
class DetectorRun:
    calibration: Calibration
    candidates: dict[str, list[Candidate]] = field(default_factory=dict)

    def alerts(self, cal: Calibration | None = None) -> list[Alert]:
        cal = cal or self.calibration
        fired = [c for name, cs in self.candidates.items() for c in cs if fires(c, cal[name])]
        fired.sort(key=lambda c: (c.detector, c.day, c.account, c.instrument_id, -c.score))
        return [Alert(f"AL-{i:05d}", c, cal[c.detector][PRIMARY[c.detector][0]]) for i, c in enumerate(fired, 1)]


def run(data: SurveillanceData, cal: Calibration | None = None) -> DetectorRun:
    cal = cal or calibration()
    return DetectorRun(cal, {name: fn(data, cal[name]) for name, fn in DETECTORS.items()})
