"""The tools of the scheduling agent, for any channel: look titles up, see a film's record and breaks, fill a gap, check a draft day.

`load_week(channel)` reads the channel's files from out/ and in/ into a `Week` (week_clock.py). `make_tools(week, track)` returns
`contract.agent.Tool` objects over it, so the agent loop of contract/agent.py can call them. Every tool is plain code and returns
plain data, so the agent never has to calculate a time or a rule.

    list_titles(theme, kind)             usable titles of a planned theme
    series_episodes(series_id)           a series' episodes in order, and which one plays next
    film_record(title_id)                one film's track record
    fresh_films(days, theme, on_date)    films not aired for that many days before a date, best average hours first
    break_plan(title_id, daypart)        where the breaks of a film fall and how long it is on air
    fill_gap(minutes, themes)            episodes that would fit a gap of that many minutes
    check_day(day, draft)                every rule on a draft day; fix the errors until there are none
"""

from __future__ import annotations

import csv
import json
from datetime import date, timedelta
from pathlib import Path

from pydantic import BaseModel, Field

from contract.agent import Tool  # noqa: E402
from fastlib.break_plan import (
    ad_spots,
    break_marks,
    load_rules,
    on_air_minutes,
    rule_for,
)
from fastlib.channels import pick
from fastlib.film_tracker import fresh_films as tracker_fresh
from fastlib.paths import setting_file
from fastlib.schedule_settings import load_settings
from fastlib.stages import stage_path
from fastlib.week_clock import AD_PER_STARTED_HOUR, DAY, Week, clock_text

HERE = Path(__file__).parent
DATA = HERE.parent / "data" / "out"
LAUNCH_OFFSET_DAYS = 7


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def load_week(
    channel: str, src: Path = DATA / "in", out: Path = DATA / "output"
) -> tuple[Week, list[dict[str, str]]]:
    """The week of a channel and its film track record."""
    pool = {
        r["title_id"]: r
        for r in read(stage_path(out, f"{channel}_schedule_pool_stage6.csv"))
    }
    track = read(stage_path(out, f"{channel}_film_track_record_stage6.csv"))
    plan = json.loads(
        (stage_path(out, f"{channel}_plan_themes_stage6.json")).read_text(
            encoding="utf-8"
        )
    )
    demand = json.loads(
        (setting_file(src, "time_demand.json")).read_text(encoding="utf-8")
    )
    as_of = date.fromisoformat(
        json.loads((src / "meta.json").read_text(encoding="utf-8"))["as_of_date"]
    )
    week = Week(
        pool=pool,
        planned={a["theme"] for a in plan["accepted"]},
        slots=[
            {"name": p["name"], "from": p["from"], "to": p["to"]}
            for p in demand["dayparts"]
        ],
        rules=load_rules(setting_file(src, "break_rules.json")),
        first_day=as_of + timedelta(days=LAUNCH_OFFSET_DAYS),
        as_of=as_of,
        settings=load_settings(setting_file(src, "schedule_settings.json")),
        last_aired={
            r["title_id"]: date.fromisoformat(r["last_aired"])
            for r in track
            if r["last_aired"]
        },
    )
    return week, track


class ListTitles(BaseModel):
    theme: str = Field(description="a planned theme")
    kind: str = Field(default="", description="film or episode; empty for both")


class SeriesEpisodes(BaseModel):
    series_id: str


class FilmRecord(BaseModel):
    title_id: str


class FreshFilms(BaseModel):
    days: int = Field(
        default=14,
        description="not aired for at least this many days before on_date",
    )
    theme: str = Field(default="", description="a planned theme; empty for all")
    on_date: str = Field(
        default="",
        description="YYYY-MM-DD, the day the film would air; empty for the first day of the week",
    )


class BreakPlan(BaseModel):
    title_id: str
    daypart: str = Field(
        default="", description="the daypart the film starts in; decides the break rule"
    )


class FillGap(BaseModel):
    minutes: float = Field(description="the gap to fill, in minutes")
    themes: list[str] = Field(
        default_factory=list,
        description="planned themes to take episodes from; empty for all",
    )


class CheckDay(BaseModel):
    day: int = Field(description="0 for the first day of the week, up to 6")
    draft: list[dict] = Field(
        description='ordered items: {"title_id": "T0199"} or {"pad_minutes": 5}'
    )


def _short(r: dict) -> dict:
    return {
        k: r[k]
        for k in (
            "title_id",
            "title",
            "kind",
            "series_id",
            "episode_no",
            "duration_min",
            "on_air_minutes",
            "theme",
        )
    }


def make_tools(week: Week, track: list[dict[str, str]]) -> list[Tool]:
    def list_titles(a: ListTitles) -> object:
        if a.theme not in week.planned:
            return {
                "error": f"{a.theme} is not a planned theme; the planned themes are {sorted(week.planned)}"
            }
        return [
            _short(r)
            for r in week.pool.values()
            if r["theme"] == a.theme and (not a.kind or r["kind"] == a.kind)
        ]

    def series_episodes(a: SeriesEpisodes) -> object:
        eps = sorted(
            (r for r in week.pool.values() if r["series_id"] == a.series_id),
            key=lambda r: int(r["episode_no"] or 0),
        )
        if not eps:
            return {"error": f"no series {a.series_id} in the pool"}
        played = [r for r in week.airings if r["series_id"] == a.series_id]
        last = int(played[-1]["episode_no"] or 0) if played else None
        order = [int(e["episode_no"] or 0) for e in eps]
        nxt = order[(order.index(last) + 1) % len(order)] if last in order else order[0]
        return {
            "theme": eps[0]["theme"],
            "next_episode": nxt,
            "episodes": [_short(e) for e in eps],
        }

    def film_record(a: FilmRecord) -> object:
        return next(
            (r for r in track if r["title_id"] == a.title_id),
            {"error": f"{a.title_id} is not a usable film of this channel"},
        )

    def fresh_films(a: FreshFilms) -> object:
        on = date.fromisoformat(a.on_date) if a.on_date else week.first_day
        ok = [
            r
            for r in tracker_fresh(track, 0, a.theme or None)
            if r["theme"] in week.planned
            and week.fresh(r["title_id"], on, week.airings, a.days)
        ]
        return [
            {
                k: r[k]
                for k in (
                    "title_id",
                    "title",
                    "theme",
                    "duration_min",
                    "avg_hours_per_airing",
                    "days_since",
                    "best_daypart",
                )
            }
            for r in ok[:15]
        ]

    def break_plan(a: BreakPlan) -> object:
        t = week.pool.get(a.title_id)
        if t is None or t["kind"] != "film":
            return {"error": f"{a.title_id} is not a film of the pool"}
        rule = rule_for(week.rules, a.daypart or None)
        d, seg, brk = (
            float(t["duration_min"]),
            rule["segment_minutes"],
            rule["break_minutes"],
        )
        marks = break_marks(d, seg)
        return {
            "rule": rule["name"],
            "film_minutes": d,
            "break_at_film_minutes": marks,
            "break_minutes": brk,
            "spots_per_break": ad_spots(brk, week.rules["ad"]["spot_seconds"]),
            "on_air_minutes": on_air_minutes(d, seg, brk),
        }

    def fill_gap(a: FillGap) -> object:
        used_next = {}
        for r in sorted(
            week.pool.values(),
            key=lambda r: (r["series_id"], int(r["episode_no"] or 0)),
        ):
            if (
                r["kind"] == "episode"
                and (not a.themes or r["theme"] in a.themes)
                and r["theme"] in week.planned
            ):
                used_next.setdefault(r["series_id"], r)
        out = []
        for s, e in used_next.items():
            played = [x for x in week.airings if x["series_id"] == s]
            if played:  # the episode after the last one played
                order = sorted(
                    (r for r in week.pool.values() if r["series_id"] == s),
                    key=lambda r: int(r["episode_no"] or 0),
                )
                ids = [int(r["episode_no"] or 0) for r in order]
                last = int(played[-1]["episode_no"] or 0)
                e = order[(ids.index(last) + 1) % len(ids)] if last in ids else e
            need = float(e["duration_min"]) + AD_PER_STARTED_HOUR
            if need <= a.minutes:
                out.append(_short(e) | {"needs_minutes": need})
        return sorted(out, key=lambda r: -r["needs_minutes"])[:10]

    def check_day(a: CheckDay) -> object:
        if not 0 <= a.day < week.days:
            return {"error": f"day must be 0 to {week.days - 1}"}
        r = week.check_day(a.day, a.draft)
        films = [
            {
                "title_id": x["title_id"],
                "starts": clock_text(x["start"], week.first_day),
                "ends": clock_text(x["end"], week.first_day),
            }
            for x in r["rows"]
            if x["kind"] == "film"
        ]
        return {
            "ok": r["ok"],
            "errors": r["errors"],
            "starts_at": r["starts_at"],
            "ends_at": r["ends_at"],
            "films": films,
        }

    return [
        Tool(
            "list_titles",
            "Usable titles of a planned theme, with their length and on-air minutes.",
            ListTitles,
            list_titles,
        ),
        Tool(
            "series_episodes",
            "A series' episodes in order and which episode plays next.",
            SeriesEpisodes,
            series_episodes,
        ),
        Tool(
            "film_record",
            "One film's track record: airings, hours, last aired, best daypart.",
            FilmRecord,
            film_record,
        ),
        Tool(
            "fresh_films",
            "Films not aired for enough days before a date, best average hours first.",
            FreshFilms,
            fresh_films,
        ),
        Tool(
            "break_plan",
            "Where the breaks of a film fall, how many ad spots each holds and how long the film is on air.",
            BreakPlan,
            break_plan,
        ),
        Tool(
            "fill_gap",
            "Episodes (the next of each series) that fit a gap of some minutes.",
            FillGap,
            fill_gap,
        ),
        Tool(
            "check_day",
            "Runs every rule on a draft day and returns the errors; fix them until there are none.",
            CheckDay,
            check_day,
        ),
    ]


if __name__ == "__main__":
    week, track = load_week(pick(None)[0])
    tools = make_tools(week, track)
    print(
        f"{len(week.pool)} titles, planned themes {sorted(week.planned)}, week starts {week.first_day}"
    )
    for t in tools:
        print(t.describe())
    fresh = next(t for t in tools if t.name == "fresh_films").fn(
        FreshFilms(theme=sorted(week.planned)[0], on_date=str(week.first_day))
    )
    print("\nfresh_films for the first weekend day:", json.dumps(fresh[:2], indent=1))
    first = week.first_day + timedelta(days=0)
    print("first day", first, first.strftime("%A"), "| minutes in a day", DAY)
