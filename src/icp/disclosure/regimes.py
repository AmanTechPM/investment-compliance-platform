"""Disclosure regimes as small state machines over a daily holding series.

Each regime reads a series of ``Point(day, shares, denominator)`` for one issuer and aggregation group, and emits the
obligations it creates, with the deadline on the calendar the rule names. Percentages are compared with exact integer
arithmetic: a holding of exactly 5% is not "more than 5%". The rules are paraphrased from the sources listed in
``docs/regulatory-sources.md``; thresholds that are policy choices (what counts as a material change) are parameters.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from fractions import Fraction

from icp.core.calendars import EU_MARKET, IN_MARKET, UK_MARKET, US_MARKET, US_SEC, Calendar, is_quarter_end

UK_NEW_REGIME = date(2026, 7, 13)


@dataclass(frozen=True)
class Point:
    day: date
    shares: int
    denominator: int

    @property
    def pct(self) -> Fraction:
        return Fraction(self.shares * 100, self.denominator) if self.denominator else Fraction(0)


@dataclass(frozen=True)
class Obligation:
    regime: str
    kind: str
    issuer_id: str
    group: str
    event_date: date
    deadline: datetime
    pct: float
    detail: str
    cause: str = "trade"
    public: bool = False
    hard_limit: bool = False

    @property
    def key(self) -> tuple[str, str, str, str, date]:
        return (self.regime, self.kind, self.issuer_id, self.group, self.event_date)


def _end_of_day(cal: Calendar, d: date) -> datetime:
    return cal.at(d, 23, 59)


def _edgar_cutoff(d: date) -> datetime:
    """Schedules 13D and 13G filed by 10 p.m. Eastern time get that day's filing date (Regulation S-T 13(a)(4))."""
    return US_SEC.at(d, 22, 0)


def cause_of(prev: Point, cur: Point, level: Callable[[int, int], int]) -> str:
    """Did the level change because of trading, a change in the denominator (a corporate action), or both?"""
    target = level(cur.shares, cur.denominator)
    if level(cur.shares, prev.denominator) == target:
        return "trade"
    if level(prev.shares, cur.denominator) == target:
        return "corporate action"
    return "trade and corporate action"


class Regime(ABC):
    name: str = ""
    measure: str = "long"  # "long" (beneficial ownership) or "net_short"
    group_kind: str = "firm"  # "firm" (all funds of the manager) or "investor_group"

    @abstractmethod
    def run(self, issuer_id: str, group: str, initial: Point, series: Iterable[Point]) -> list[Obligation]:
        """The obligations a series of holdings creates, starting from the holding before the first point."""

    def _ob(
        self,
        kind: str,
        issuer_id: str,
        group: str,
        point: Point,
        deadline: datetime,
        detail: str,
        cause: str = "trade",
        **flags: bool,
    ) -> Obligation:
        return Obligation(
            self.name, kind, issuer_id, group, point.day, deadline, round(float(point.pct), 4), detail, cause, **flags
        )


class Schedule13G(Regime):
    """Qualified institutional investor (Rule 13d-1(b), as amended in 2023).

    Initial filing: the earlier of 45 days after a quarter-end at which ownership is above 5%, and five business days
    after a month-end at which it is above 10%. Amendments: five business days after a month-end above 10%, and after
    each later change of more than 5%; within 45 days of a quarter-end for any material change, including dropping to
    5% or below. Days count SEC business days; a deadline on a weekend or federal holiday moves to the next one.
    """

    name = "US 13G"

    def __init__(self, material_change: float = 1.0) -> None:
        self.material_change = Fraction(str(material_change))

    def run(self, issuer_id: str, group: str, initial: Point, series: Iterable[Point]) -> list[Obligation]:
        out: list[Obligation] = []
        p0 = initial.pct
        filed, last, above_ten, ten_ref = p0 > 5, p0, p0 > 10, p0
        prev = initial

        def level(s: int, d: int) -> int:
            pct = Fraction(s * 100, d)
            return 2 if pct > 10 else 1 if pct > 5 else 0

        for pt in series:  # month-end points only
            p, quarter = pt.pct, is_quarter_end(pt.day)
            five_bd = _edgar_cutoff(US_SEC.add_business_days(pt.day, 5))
            forty_five = _edgar_cutoff(US_SEC.roll_forward(pt.day + timedelta(days=45)))
            cause = cause_of(prev, pt, level)
            pending = next((i for i, o in enumerate(out) if o.kind == "initial filing" and o.deadline > five_bd), None)
            if not filed:
                if p > 10:
                    out.append(
                        self._ob("initial filing", issuer_id, group, pt, five_bd, "above 10% at a month-end", cause)
                    )
                    filed, last, above_ten, ten_ref = True, p, True, p
                elif quarter and p > 5:
                    out.append(
                        self._ob("initial filing", issuer_id, group, pt, forty_five, "above 5% at a quarter-end", cause)
                    )
                    filed, last = True, p
            else:
                if p > 10 and not above_ten and pending is not None:  # the earlier of the two deadlines applies
                    first = out[pending]
                    out[pending] = replace(
                        first,
                        deadline=five_bd,
                        detail=f"{first.detail}; brought forward: above 10% at the {pt.day:%d %b} month-end",
                    )
                    above_ten, ten_ref, last = True, p, p
                elif p > 10 and not above_ten:
                    out.append(self._ob("amendment", issuer_id, group, pt, five_bd, "above 10% at a month-end", cause))
                    above_ten, ten_ref, last = True, p, p
                elif above_ten and abs(p - ten_ref) > 5:
                    note = "; now at or below 5%" if p <= 5 else "; now at or below 10%" if p <= 10 else ""
                    out.append(
                        self._ob(
                            "amendment",
                            issuer_id,
                            group,
                            pt,
                            five_bd,
                            f"moved more than 5% since the last 10% report{note}",
                            cause,
                        )
                    )
                    ten_ref, last, above_ten, filed = p, p, p > 10, p > 5
                elif quarter and p <= 5:
                    out.append(
                        self._ob(
                            "amendment", issuer_id, group, pt, forty_five, "no longer above 5% at a quarter-end", cause
                        )
                    )
                    filed = above_ten = False
                elif quarter and abs(p - last) >= self.material_change:
                    out.append(
                        self._ob(
                            "amendment", issuer_id, group, pt, forty_five, "material change at a quarter-end", cause
                        )
                    )
                    last = p
            prev = pt
        return out


class Schedule13D(Regime):
    """Holders with control intent: within five business days of exceeding 5%; amendments within two business days
    of a material change (an acquisition or disposition of 1% or more is deemed material)."""

    name = "US 13D"

    def __init__(self, material_change: float = 1.0) -> None:
        self.material_change = Fraction(str(material_change))

    def run(self, issuer_id: str, group: str, initial: Point, series: Iterable[Point]) -> list[Obligation]:
        out: list[Obligation] = []
        filed, last, prev = initial.pct > 5, initial.pct, initial
        for pt in series:
            p = pt.pct
            cause = cause_of(prev, pt, lambda s, d: int(Fraction(s * 100, d) > 5))
            if not filed and p > 5:
                due = _edgar_cutoff(US_SEC.add_business_days(pt.day, 5))
                out.append(
                    self._ob("initial filing", issuer_id, group, pt, due, "exceeded 5% with control intent", cause)
                )
                filed, last = True, p
            elif filed and p <= 5:
                due = _edgar_cutoff(US_SEC.add_business_days(pt.day, 2))
                out.append(self._ob("amendment", issuer_id, group, pt, due, "no longer above 5%", cause))
                filed = False
            elif filed and abs(p - last) >= self.material_change:
                due = _edgar_cutoff(US_SEC.add_business_days(pt.day, 2))
                out.append(
                    self._ob(
                        "amendment",
                        issuer_id,
                        group,
                        pt,
                        due,
                        f"changed by {float(p - last):+.2f}% since the last filing",
                    )
                )
                last = p
            prev = pt
        return out


def _band(shares: int, denominator: int, floor_band: int) -> int:
    """Net short position in 0.1% steps of issued share capital; zero below the notification threshold."""
    if shares <= 0 or denominator <= 0:
        return 0
    band = shares * 1000 // denominator
    return band if band >= floor_band else 0


class ShortSelling(Regime):
    """Net short positions in shares, notified privately at a threshold and each 0.1% step above (both directions),
    and published individually at 0.5% and each step above, where the regime still requires it."""

    measure = "net_short"

    def __init__(
        self, name: str, calendar: Calendar, notify_floor: int, versions: list[tuple[date, bool, tuple[int, int]]]
    ) -> None:
        """``versions``: (effective from, individual public disclosure?, deadline as local (hour, minute))."""
        self.name, self.calendar, self.notify_floor, self.versions = name, calendar, notify_floor, versions

    def version(self, d: date) -> tuple[bool, tuple[int, int]]:
        current = self.versions[0]
        for v in self.versions:
            if v[0] <= d:
                current = v
        return current[1], current[2]

    def run(self, issuer_id: str, group: str, initial: Point, series: Iterable[Point]) -> list[Obligation]:
        out: list[Obligation] = []
        floor = self.notify_floor
        prev = initial
        for pt in series:
            band_prev, band = _band(prev.shares, prev.denominator, floor), _band(pt.shares, pt.denominator, floor)
            if band != band_prev:
                public_regime, (hh, mm) = self.version(pt.day)
                due = self.calendar.at(self.calendar.add_business_days(pt.day, 1), hh, mm)
                cause = cause_of(prev, pt, lambda s, d: _band(s, d, floor))
                detail = f"net short band {band_prev / 10:.1f}% -> {band / 10:.1f}%"
                out.append(self._ob("notification", issuer_id, group, pt, due, detail, cause))
                pub_prev, pub = (b if b >= 5 else 0 for b in (band_prev, band))
                if public_regime and pub != pub_prev:
                    out.append(self._ob("public disclosure", issuer_id, group, pt, due, detail, cause, public=True))
            prev = pt
        return out


def eu_short_selling() -> ShortSelling:
    """EU SSR: notify the authority from 0.1% (Delegated Regulation 2022/27), publish from 0.5%; by 15:30 on the
    following trading day."""
    return ShortSelling("EU SSR", EU_MARKET, 1, [(date(2000, 1, 1), True, (15, 30))])


def uk_short_selling() -> ShortSelling:
    """UK: notify the FCA from 0.2%. Until 12 July 2026: by 15:30 on the next trading day, with individual public
    disclosure from 0.5%. From 13 July 2026 (Short Selling Regulations 2025, PS26/5): by 23:59 on T+1, and the FCA
    publishes anonymised aggregate positions instead of individual ones."""
    return ShortSelling("UK SSR", UK_MARKET, 2, [(date(2000, 1, 1), True, (15, 30)), (UK_NEW_REGIME, False, (23, 59))])


class IndiaSast(Regime):
    """SEBI takeover code, Regulation 29: disclose on reaching 5% (with persons acting in concert), then every change
    of more than 2% since the last disclosure, within two working days."""

    name = "India SAST"
    group_kind = "investor_group"

    def run(self, issuer_id: str, group: str, initial: Point, series: Iterable[Point]) -> list[Obligation]:
        out: list[Obligation] = []
        last = initial.pct if initial.pct >= 5 else None
        prev = initial
        for pt in series:
            p = pt.pct
            due = _end_of_day(IN_MARKET, IN_MARKET.add_business_days(pt.day, 2))
            if last is None and p >= 5:
                cause = cause_of(prev, pt, lambda s, d: int(Fraction(s * 100, d) >= 5))
                out.append(self._ob("Reg 29(1) disclosure", issuer_id, group, pt, due, "holding reached 5%", cause))
                last = p
            elif last is not None and abs(p - last) > 2:
                out.append(
                    self._ob(
                        "Reg 29(2) disclosure",
                        issuer_id,
                        group,
                        pt,
                        due,
                        f"changed by {float(p - last):+.2f}% since the last disclosure",
                    )
                )
                last = p if p >= 5 else None
            prev = pt
        return out


class IndiaFpiLimit(Regime):
    """A foreign portfolio investor with its investor group must hold less than 10% of an Indian company's paid-up
    equity on a fully diluted basis. A breach must be divested, or reclassified as foreign direct investment, within
    five trading days of the settlement of the trades that caused it (settlement modelled as T+1)."""

    name = "India FPI limit"
    group_kind = "investor_group"

    def run(self, issuer_id: str, group: str, initial: Point, series: Iterable[Point]) -> list[Obligation]:
        out: list[Obligation] = []
        in_breach = initial.pct >= 10
        prev = initial
        for pt in series:
            if not in_breach and pt.pct >= 10:
                settlement = IN_MARKET.add_business_days(pt.day, 1)
                due = _end_of_day(IN_MARKET, IN_MARKET.add_business_days(settlement, 5))
                cause = cause_of(prev, pt, lambda s, d: int(Fraction(s * 100, d) >= 10))
                out.append(
                    self._ob(
                        "limit breach: divest or reclassify",
                        issuer_id,
                        group,
                        pt,
                        due,
                        "investor group at or above 10%",
                        cause,
                        hard_limit=True,
                    )
                )
                in_breach = True
            elif in_breach and pt.pct < 10:
                out.append(
                    self._ob(
                        "breach resolved",
                        issuer_id,
                        group,
                        pt,
                        _end_of_day(IN_MARKET, pt.day),
                        "investor group back below 10%",
                    )
                )
                in_breach = False
            prev = pt
        return out


def market_calendar_for(regime: Regime) -> Calendar:
    return {"EU SSR": EU_MARKET, "UK SSR": UK_MARKET, "India SAST": IN_MARKET, "India FPI limit": IN_MARKET}.get(
        regime.name, US_MARKET
    )
