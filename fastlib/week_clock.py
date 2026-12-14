"""The clock of a channel's week: lays a day's ordered titles on the clock and checks every rule. Pure code, any channel.

A draft day is an ordered list of items: {"title_id": "T0199"} or {"pad_minutes": 5} (extra ad minutes, at most PAD_MAX, used to
reach a daypart start). The week is one continuous run from 00:00 of its first day, so a title may run past midnight and the next
day starts where it ended (`Week.start_minute`). Times are minutes from the start of the week.

layout():
  film      on air for its length plus its breaks, by the rule of the daypart it starts in (in/break_rules.json); the parts (film and
            break) are kept with their minutes
  episode   consecutive episodes of one series play back to back in a block of at most EPISODE_BLOCK_MINUTES of content, with 6 ad
            minutes for every started hour of the block, shared out as one break after each episode
check_day() returns the errors of a draft; check_week() the errors of the whole week. They test:
  titles are in the pool and in a planned theme; a pad is 0 to PAD_MAX minutes; no title restarts within 24 hours of its last end;
  a series plays in episode order; the day is covered from its start to 24:00 and does not run over by more than MAX_SPILL minutes;
  every planned theme is on air in the day; on a weekend day a fresh film starts in the first PAD_MAX minutes of prime time
  (fresh: not aired for RECENT_DAYS days, counting this week's own airings); the week is continuous and every planned theme has at
  least MIN_SHARE of it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from fastlib.break_plan import on_air_minutes, rule_for, timeline
from fastlib.schedule_settings import DEFAULTS

DAY = 1440
PAD_MAX = 10
EPISODE_BLOCK_MINUTES = 120
AD_PER_STARTED_HOUR = 6
MAX_SPILL = 300  # minutes a day's last title may run into the next day
RECENT_DAYS = 14
MIN_SHARE = 0.20


def daypart_of(minute_of_day: float, slots: list[dict]) -> str:
    hour = int(minute_of_day // 60) % 24
    return next(
        (s["name"] for s in slots if s["from"] <= hour < s["to"]), slots[-1]["name"]
    )


def layout(
    draft: list[dict],
    start: float,
    pool: dict[str, dict],
    rules: dict,
    slots: list[dict],
    block_minutes: float = EPISODE_BLOCK_MINUTES,
) -> list[dict]:
    """The draft on the clock, back to back from `start`: one row for each title, each pad and each film part break."""
    rows: list[dict] = []
    clock, i = start, 0
    while i < len(draft):
        item = draft[i]
        if "pad_minutes" in item:
            m = float(item["pad_minutes"])
            rows.append(_blank("pad", "", clock, clock + m, m))
            clock, i = clock + m, i + 1
            continue
        t = pool.get(item.get("title_id", ""))
        if t is None:
            rows.append(_blank("unknown", item.get("title_id", ""), clock, clock, 0.0))
            i += 1
            continue
        length = float(t["duration_min"])
        if t["kind"] == "film":
            rule = rule_for(rules, daypart_of(clock % DAY, slots))
            air = on_air_minutes(length, rule["segment_minutes"], rule["break_minutes"])
            parts = [
                p | {"from": clock + float(p["from"]), "to": clock + float(p["to"])}
                for p in timeline(
                    length, rule["segment_minutes"], rule["break_minutes"]
                )
            ]
            rows.append(
                _row(t, clock, clock + air, length, air - length, parts, rule["name"])
            )
            clock, i = clock + air, i + 1
            continue
        block = [
            t
        ]  # an episode: take the following episodes of the same series into its block
        content = length
        j = i + 1
        while (
            j < len(draft)
            and "title_id" in draft[j]
            and (nxt := pool.get(draft[j]["title_id"]))
            and nxt["kind"] != "film"
            and nxt["series_id"] == t["series_id"]
            and content + float(nxt["duration_min"]) <= block_minutes
        ):
            block.append(nxt)
            content += float(nxt["duration_min"])
            j += 1
        ads = AD_PER_STARTED_HOUR * math.ceil(content / 60)
        share = ads / len(block)  # the block's ad minutes, one break after each episode
        for e in block:
            d = float(e["duration_min"])
            parts = [
                {"part": "film", "from": 0.0, "to": d, "film_from": 0.0, "film_to": d},
                {"part": "break", "from": d, "to": d + share},
            ]
            rows.append(_row(e, clock, clock + d + share, d, share, parts, "block"))
            clock += d + share
        i = j
    return rows


def _blank(kind: str, title_id: str, start: float, end: float, ads: float) -> dict:
    return {
        "kind": kind,
        "title_id": title_id,
        "title": "",
        "theme": "",
        "series_id": "",
        "episode_no": "",
        "start": start,
        "end": end,
        "content": 0.0,
        "ads": ads,
        "parts": [],
        "rule": "",
    }


def _row(
    t: dict,
    start: float,
    end: float,
    content: float,
    ads: float,
    parts: list,
    rule: str,
) -> dict:
    return {
        "kind": t["kind"],
        "title_id": t["title_id"],
        "title": t["title"],
        "theme": t["theme"],
        "series_id": t["series_id"],
        "episode_no": t["episode_no"],
        "start": start,
        "end": end,
        "content": content,
        "ads": ads,
        "parts": parts,
        "rule": rule,
    }


def clock_text(minute: float, first_day: date) -> str:
    return (
        datetime.combine(first_day, datetime.min.time())
        + timedelta(minutes=round(minute))
    ).strftime("%a %d %H:%M")


@dataclass
class Week:
    """What is known about the week: the pool, the planned themes, the rules, the history, and the days committed so far."""

    pool: dict[str, dict]
    planned: set[str]
    slots: list[dict]
    rules: dict
    first_day: date
    as_of: date
    last_aired: dict[str, date] = field(
        default_factory=dict
    )  # title_id -> date of its last airing in the history
    airings: list[dict] = field(
        default_factory=list
    )  # committed rows of the days so far
    days: int = 7
    settings: dict = field(default_factory=dict)

    def s(self, key: str):
        """A setting of the schedule stage (schedule_settings.py), the default if the week was not given one."""
        return self.settings.get(key, DEFAULTS[key])

    def start_minute(self, day: int) -> float:
        """Where a day starts: the end of the last committed airing, or midnight of the day when nothing is committed."""
        return (
            max([a["end"] for a in self.airings] + [day * DAY])
            if self.airings
            else day * DAY
        )

    def prime_start(self) -> int:
        return next(s["from"] for s in self.slots if s["name"] == "prime time") * 60

    def fresh(
        self, title_id: str, on: date, earlier: list[dict], days: int | None = None
    ) -> bool:
        """Not aired for `days` days before `on`, counting this week's own airings before it (a never-aired film is fresh)."""
        days = self.s("recent_days") if days is None else days
        last = self.last_aired.get(title_id)
        for a in earlier:
            if a["title_id"] == title_id:
                d = self.first_day + timedelta(days=int(a["start"] // DAY))
                last = d if last is None else max(last, d)
        return last is None or (on - last).days >= days

    def check_day(self, day: int, draft: list[dict]) -> dict:
        start = self.start_minute(day)
        rows = layout(
            draft,
            start,
            self.pool,
            self.rules,
            self.slots,
            self.s("episode_block_minutes"),
        )
        errors = self._rule_errors(day, rows, [a for a in self.airings])
        end_of_day = (day + 1) * DAY
        end = rows[-1]["end"] if rows else start
        if end < end_of_day:
            errors.append(
                f"the day ends at {clock_text(end, self.first_day)}, {end_of_day - end:.0f} minutes before 24:00; add titles"
            )
        elif day < self.days - 1 and end - end_of_day > self.s("max_spill_minutes"):
            errors.append(
                f"the last title runs {end - end_of_day:.0f} minutes into the next day, more than {self.s('max_spill_minutes')}"
            )
        planned_on_air = {
            r["theme"]
            for r in rows
            if r["kind"] in ("film", "episode") and r["start"] < end_of_day
        }
        if self.s("every_theme_every_day"):
            errors += [
                f"planned theme {t} is not on air this day"
                for t in sorted(self.planned - planned_on_air)
            ]
        if (self.first_day + timedelta(days=day)).weekday() >= 5:
            errors += self._weekend_peak(day, rows)
        return {
            "ok": not errors,
            "errors": errors,
            "starts_at": clock_text(start, self.first_day),
            "ends_at": clock_text(end, self.first_day),
            "airings": len(rows),
            "rows": rows,
        }

    def commit(self, rows: list[dict]) -> None:
        self.airings += rows

    def _rule_errors(self, day: int, rows: list[dict], before: list[dict]) -> list[str]:
        errors: list[str] = []
        last_end: dict[str, float] = {}
        last_ep: dict[str, int] = {}
        for a in before:
            if a["title_id"]:
                last_end[a["title_id"]] = a["end"]
            if a["kind"] == "episode":
                last_ep[a["series_id"]] = int(a["episode_no"] or 0)
        for r in rows:
            if r["kind"] == "unknown":
                errors.append(f"{r['title_id']!r} is not in the pool")
                continue
            if r["kind"] == "pad":
                if not 0 <= r["end"] - r["start"] <= self.s("pad_max_minutes"):
                    errors.append(
                        f"a pad of {r['end'] - r['start']:g} minutes is outside 0 to {self.s('pad_max_minutes')}"
                    )
                continue
            if r["theme"] not in self.planned:
                errors.append(
                    f"{r['title_id']} {r['title']} has theme {r['theme']}, which is not planned"
                )
            if r["title_id"] in last_end and r["start"] - last_end[r["title_id"]] < DAY:
                errors.append(
                    f"{r['title_id']} {r['title']} restarts {r['start'] - last_end[r['title_id']]:.0f} minutes after it ended, under 24 hours"
                )
            if r["kind"] == "episode":
                order = sorted(
                    int(p["episode_no"] or 0)
                    for p in self.pool.values()
                    if p["series_id"] == r["series_id"]
                )
                prev = last_ep.get(r["series_id"])
                want = (
                    order[(order.index(prev) + 1) % len(order)]
                    if prev in order
                    else None
                )
                if want is not None and int(r["episode_no"] or 0) != want:
                    errors.append(
                        f"series {r['series_id']} plays episode {r['episode_no']} after {prev}; the next is {want}"
                    )
                last_ep[r["series_id"]] = int(r["episode_no"] or 0)
            last_end[r["title_id"]] = r["end"]
        return errors

    def _weekend_peak(self, day: int, rows: list[dict]) -> list[str]:
        prime = day * DAY + self.prime_start()
        opening = [
            r
            for r in rows
            if r["kind"] == "film"
            and prime <= r["start"] <= prime + self.s("pad_max_minutes")
        ]
        if not opening:
            return [
                f"on {self.first_day + timedelta(days=day)} a film must start in the first {self.s('pad_max_minutes')} minutes of prime time ({clock_text(prime, self.first_day)})"
            ]
        earlier = self.airings + [
            r for r in rows if r["end"] <= opening[0]["start"] and r is not opening[0]
        ]
        on = self.first_day + timedelta(days=day)
        return (
            []
            if self.fresh(opening[0]["title_id"], on, earlier)
            else [
                f"{opening[0]['title_id']} {opening[0]['title']} opens prime time but aired within the last {self.s('recent_days')} days"
            ]
        )

    def check_week(self) -> dict:
        errors: list[str] = []
        rows = sorted(self.airings, key=lambda r: r["start"])
        total = self.days * DAY
        if not rows or rows[0]["start"] != 0:
            errors.append("the week does not start at 00:00 of the first day")
        errors += [
            f"gap or overlap at {clock_text(b['start'], self.first_day)}"
            for a, b in zip(rows, rows[1:], strict=False)
            if abs(b["start"] - a["end"]) > 1e-6
        ]
        if rows and rows[-1]["end"] < total:
            errors.append(
                f"the week ends at {clock_text(rows[-1]['end'], self.first_day)}, before the end of the last day"
            )
        minutes: dict[str, float] = {t: 0.0 for t in self.planned}
        for r in rows:
            if r["theme"] in minutes:
                minutes[r["theme"]] += max(0.0, min(r["end"], total) - r["start"])
        share = {t: m / total for t, m in minutes.items()}
        errors += [
            f"theme {t} has {100 * s:.0f}% of the week, below {self.s('min_theme_share_percent'):.0f}%"
            for t, s in sorted(share.items())
            if s < self.s("min_theme_share_percent") / 100
        ]
        return {
            "ok": not errors,
            "errors": errors,
            "share_percent": {t: round(100 * s, 1) for t, s in sorted(share.items())},
        }
