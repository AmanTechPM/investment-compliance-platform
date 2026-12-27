"""Does the plan meet the regulatory dates? A week-by-week schedule of the backlog for a given team size.

Each work item has an effort in engineer-weeks and a cap on how many engineers can usefully work on it at once
(both assumptions). Items linked to a change-radar thread take their due date from the radar's register. Every week
the team works the open items in priority order, each up to its cap:

- a dated item whose slack (weeks to its due date, less the weeks it still needs at its cap) has fallen to
  ``urgent_slack_weeks`` goes first, least slack first;
- everything else by value (5 to 1), then due date, then id.

So regulatory work starts when it has to and value work fills the time before. The result says, for each team size,
which dated items finish late and when the backlog is done. An item that could not finish by its due date even if it
started on the first day with as many engineers as it can use is "too late for any team": no staffing fixes it, so
it needs a new date or an interim control.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

FAR = date(9999, 12, 31)
WEEK = timedelta(days=7)
HORIZON_WEEKS = 520


@dataclass(frozen=True)
class Work:
    id: str
    title: str
    product: int
    effort: float
    cap: int
    value: int
    radar: str = ""


@dataclass(frozen=True)
class Planned:
    work: Work
    due: date | None
    start: date | None
    finish: date | None

    @property
    def late(self) -> bool:
        return self.due is not None and (self.finish is None or self.finish > self.due)


def earliest_finish(w: Work, start: date) -> date:
    """The Friday of the last week, if the item starts on ``start`` with as many engineers as it can use."""
    return start + (math.ceil(w.effort / w.cap) - 1) * WEEK + timedelta(days=4)


def schedule(
    items: list[Work], due: dict[str, date], engineers: int, start: date, urgent_slack_weeks: float
) -> list[Planned]:
    remaining = {w.id: float(w.effort) for w in items}
    started: dict[str, date] = {}
    finished: dict[str, date] = {}
    week = start
    for _ in range(HORIZON_WEEKS):
        if not remaining:
            break

        def key(w: Work, week: date = week) -> tuple[Any, ...]:
            d = due.get(w.id)
            if d is not None:
                slack = (d - week).days / 7 - remaining[w.id] / w.cap
                if slack <= urgent_slack_weeks:
                    return (0, slack, w.id)
            return (1, -w.value, d or FAR, w.id)

        free = engineers
        for w in sorted((w for w in items if w.id in remaining), key=key):
            take = min(w.cap, free, math.ceil(remaining[w.id]))
            if take <= 0:
                continue
            started.setdefault(w.id, week)
            remaining[w.id] -= take
            free -= take
            if remaining[w.id] <= 0:
                finished[w.id] = week + timedelta(days=4)  # the Friday of that week
                del remaining[w.id]
        week += WEEK
    return [Planned(w, due.get(w.id), started.get(w.id), finished.get(w.id)) for w in items]


def plan(work: list[dict[str, Any]], register: list[dict[str, Any]], settings: dict[str, Any]) -> dict[str, Any]:
    """Schedule the backlog for each team size in ``settings`` and summarise."""
    dates = {row["thread"]: date.fromisoformat(row["date"]) for row in register if row["date"]}
    items = [Work(**w) for w in work]
    due = {w.id: dates[w.radar] for w in items if w.radar}
    start, target = settings["start"], settings["target"]
    hopeless = {w.id for w in items if w.id in due and earliest_finish(w, start) > due[w.id]}
    scenarios, plans = [], {}
    for n in settings["team_sizes"]:
        planned = schedule(items, due, n, start, settings["urgent_slack_weeks"])
        plans[n] = planned
        finish = max((p.finish or FAR) for p in planned)
        scenarios.append(
            {
                "engineers": n,
                "dated_items_on_time": sum(1 for p in planned if p.due and not p.late),
                "dated_items": sum(1 for p in planned if p.due),
                "late": [
                    {"id": p.work.id, "due": p.due, "finish": p.finish}
                    for p in planned
                    if p.late and p.work.id not in hopeless
                ],
                "backlog_done": None if finish == FAR else finish,
                "done_by_target": finish <= target,
            }
        )
    meets_dates = [s["engineers"] for s in scenarios if not s["late"]]
    meets_all = [s["engineers"] for s in scenarios if not s["late"] and s["done_by_target"]]
    chosen = min(meets_all) if meets_all else max(settings["team_sizes"])
    return {
        "start": start,
        "target": target,
        "too_late_for_any_team": [
            {"id": w.id, "title": w.title, "due": due[w.id], "earliest_finish": earliest_finish(w, start)}
            for w in items
            if w.id in hopeless
        ],
        "scenarios": scenarios,
        "smallest_team_meeting_dates": min(meets_dates) if meets_dates else None,
        "smallest_team_meeting_dates_and_target": min(meets_all) if meets_all else None,
        "plan_for": chosen,
        "plan": [
            {
                "id": p.work.id,
                "title": p.work.title,
                "product": p.work.product,
                "radar": p.work.radar,
                "effort": p.work.effort,
                "due": p.due,
                "start": p.start,
                "finish": p.finish,
                "late": p.late,
                "too_late_for_any_team": p.work.id in hopeless,
            }
            for p in sorted(plans[chosen], key=lambda p: (p.finish or FAR, p.work.id))
        ],
    }
