"""Business-day calendars for trading days and filing deadlines.

Holidays are computed from their rules, so the calendars work for any year. Deadlines must use the calendar the
obligation names: SEC filings count US federal business days (Columbus Day and Veterans Day are holidays even though
US exchanges are open), while short-position notifications count trading days of the relevant market.

The India calendar is a synthetic approximation (fixed-date holidays and Good Friday only). Festival holidays follow
lunar calendars and must come from the exchange's published list in production.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

ONE_DAY = timedelta(days=1)


def easter_sunday(year: int) -> date:
    """Gregorian Easter (the anonymous Meeus/Jones/Butcher algorithm)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    weekday_shift = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * weekday_shift) // 451
    month, day = divmod(h + weekday_shift - 7 * m + 114, 31)
    return date(year, month, day + 1)


def nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    """The n-th (1-based) ``weekday`` (Monday = 0) of a month."""
    first = date(year, month, 1)
    return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))


def last_weekday(year: int, month: int, weekday: int) -> date:
    nxt = date(year + (month == 12), month % 12 + 1, 1)
    last = nxt - ONE_DAY
    return last - timedelta(days=(last.weekday() - weekday) % 7)


def _observed(d: date) -> date:
    """US observance: a Saturday holiday moves to Friday, a Sunday holiday to Monday."""
    if d.weekday() == 5:
        return d - ONE_DAY
    if d.weekday() == 6:
        return d + ONE_DAY
    return d


def us_federal_holidays(year: int) -> set[date]:
    """US federal holidays (5 U.S.C. 6103), with Saturday/Sunday observance."""
    fixed = (date(year, 1, 1), date(year, 6, 19), date(year, 7, 4), date(year, 11, 11), date(year, 12, 25))
    days = {_observed(d) for d in fixed}
    days |= {
        nth_weekday(year, 1, 0, 3),  # Birthday of Martin Luther King, Jr.
        nth_weekday(year, 2, 0, 3),  # Washington's Birthday
        last_weekday(year, 5, 0),  # Memorial Day
        nth_weekday(year, 9, 0, 1),  # Labor Day
        nth_weekday(year, 10, 0, 2),  # Columbus Day
        nth_weekday(year, 11, 3, 4),  # Thanksgiving Day
    }
    if date(year + 1, 1, 1).weekday() == 5:  # next New Year's Day is observed on 31 December
        days.add(date(year, 12, 31))
    return {d for d in days if d.year == year}


def us_market_holidays(year: int) -> set[date]:
    """US equity-market holidays: federal holidays minus Columbus and Veterans Day, plus Good Friday."""
    days = {
        nth_weekday(year, 1, 0, 3),
        nth_weekday(year, 2, 0, 3),
        easter_sunday(year) - 2 * ONE_DAY,
        last_weekday(year, 5, 0),
        _observed(date(year, 6, 19)),
        _observed(date(year, 7, 4)),
        nth_weekday(year, 9, 0, 1),
        nth_weekday(year, 11, 3, 4),
        _observed(date(year, 12, 25)),
    }
    new_year = date(year, 1, 1)
    if new_year.weekday() != 5:  # a Saturday New Year's Day is not observed by the exchanges
        days.add(_observed(new_year))
    return {d for d in days if d.year == year}


def uk_bank_holidays(year: int) -> set[date]:
    """England and Wales bank holidays, with substitute days (special one-off holidays are not modelled)."""
    new_year = date(year, 1, 1)
    days = {new_year if new_year.weekday() < 5 else new_year + timedelta(days=7 - new_year.weekday())}
    easter = easter_sunday(year)
    days |= {easter - 2 * ONE_DAY, easter + ONE_DAY}
    days |= {nth_weekday(year, 5, 0, 1), last_weekday(year, 5, 0), last_weekday(year, 8, 0)}
    for d in (date(year, 12, 25), date(year, 12, 26)):
        while d.weekday() >= 5 or d in days:
            d += ONE_DAY
        days.add(d)
    return days


def target_holidays(year: int) -> set[date]:
    """TARGET closing days, used here as the trading calendar for EU venues."""
    easter = easter_sunday(year)
    return {
        date(year, 1, 1),
        easter - 2 * ONE_DAY,
        easter + ONE_DAY,
        date(year, 5, 1),
        date(year, 12, 25),
        date(year, 12, 26),
    }


def india_holidays_synthetic(year: int) -> set[date]:
    """A synthetic India market calendar: fixed-date holidays and Good Friday (festival holidays omitted)."""
    return {
        date(year, 1, 26),
        date(year, 5, 1),
        date(year, 8, 15),
        date(year, 10, 2),
        date(year, 12, 25),
        easter_sunday(year) - 2 * ONE_DAY,
    }


@dataclass
class Calendar:
    """Weekends plus a rule-generated holiday set; holidays are computed once per year."""

    name: str
    holiday_rule: Callable[[int], set[date]]
    tz: str
    _cache: dict[int, frozenset[date]] = field(default_factory=dict, repr=False, compare=False)

    def holidays(self, year: int) -> frozenset[date]:
        if year not in self._cache:
            self._cache[year] = frozenset(self.holiday_rule(year))
        return self._cache[year]

    def is_business_day(self, d: date) -> bool:
        return d.weekday() < 5 and d not in self.holidays(d.year)

    def add_business_days(self, d: date, n: int) -> date:
        """The n-th business day after ``d`` (``d`` itself is not counted)."""
        if n < 0:
            raise ValueError("n must be non-negative")
        while n:
            d += ONE_DAY
            if self.is_business_day(d):
                n -= 1
        return d

    def roll_forward(self, d: date) -> date:
        """``d`` if it is a business day, otherwise the next business day."""
        while not self.is_business_day(d):
            d += ONE_DAY
        return d

    def roll_back(self, d: date) -> date:
        while not self.is_business_day(d):
            d -= ONE_DAY
        return d

    def business_days(self, start: date, end: date) -> list[date]:
        """Business days from ``start`` to ``end``, both inclusive."""
        out, d = [], start
        while d <= end:
            if self.is_business_day(d):
                out.append(d)
            d += ONE_DAY
        return out

    def at(self, d: date, hour: int, minute: int = 0) -> datetime:
        """A local wall-clock time on ``d`` in this calendar's time zone."""
        return datetime.combine(d, time(hour, minute), tzinfo=ZoneInfo(self.tz))


US_SEC = Calendar("US federal business days (SEC filings)", us_federal_holidays, "America/New_York")
US_MARKET = Calendar("US equity market", us_market_holidays, "America/New_York")
UK_MARKET = Calendar("UK market", uk_bank_holidays, "Europe/London")
EU_MARKET = Calendar("EU venues (TARGET calendar as proxy)", target_holidays, "Europe/Paris")
IN_MARKET = Calendar("India market (synthetic)", india_holidays_synthetic, "Asia/Kolkata")

MARKET_CALENDARS = {"US": US_MARKET, "UK": UK_MARKET, "EU": EU_MARKET, "IN": IN_MARKET}


def month_end(d: date) -> date:
    nxt = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    return nxt - ONE_DAY


def is_quarter_end(d: date) -> bool:
    return d.month in (3, 6, 9, 12) and d == month_end(d)
