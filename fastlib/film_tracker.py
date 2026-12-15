"""Film track record: what each film of a channel has done on air, for the agent that plans the week.

For the usable films of a channel (out/<channel>_schedule_pool_stage6.csv, each with one theme of its own) and its telecast history
(in/channel/telecast_history.csv) it works out, for each film:
  airings, hours, avg_hours_per_airing   how often it aired in the history and how much it was watched
  first_aired, last_aired, days_since    when, and how many days before as_of_date the last airing was (blank when it never aired)
  weekday_airings, weekend_airings       and weekend_peak_airings: Saturday and Sunday starts in the prime-time daypart
  best_daypart                           the daypart (in/time_demand.json) where it got the most hours
  theme, in_plan                         the film's own theme (schedule_pool.py) and whether the channel plans that theme
Writes out/<channel>_film_track_record_stage6.csv. The two functions below are what the agent calls as tools:
  film_record(rows, title_id)            one film's record
  fresh_films(rows, days, theme)         films not aired for at least `days` days (never aired counts), best average hours first

    python tests/code-test/film_tracker.py [--channel FC01]
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

from fastlib.channels import CHANNEL_HELP, pick
from fastlib.paths import setting_file
from fastlib.stages import stage_path
from fastlib.time_slots import span, split_by_slot

HERE = Path(__file__).parent
DATA = HERE.parent / "data" / "out"
COLUMNS = [
    "title_id", "title", "year", "genre", "duration_min", "theme", "in_plan", "airings", "hours", "avg_hours_per_airing", "first_aired", "last_aired",
    "days_since", "weekday_airings", "weekend_airings", "weekend_peak_airings", "best_daypart",
]  # fmt: skip


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def track_record(
    films: dict[str, dict[str, str]],
    history: list[dict[str, str]],
    slots: list[dict],
    as_of: date,
) -> list[dict[str, str]]:
    """One row for each film in `films` (title_id -> row with title, year, genre, duration_min, theme, in_plan), aired or not."""
    airs: dict[str, list[dict[str, str]]] = defaultdict(list)
    for h in history:
        if h["kind"] == "film" and h["title_id"] in films:
            airs[h["title_id"]].append(h)
    prime = next((s for s in slots if s["name"] == "prime time"), None)
    rows = []
    for tid, f in films.items():
        mine = sorted(airs[tid], key=lambda h: (h["date"], h["start"]))
        by_part: dict[str, float] = defaultdict(float)
        weekend = peak = 0
        for h in mine:
            start, end = span(h)
            total = (end - start).total_seconds() / 60
            for name, minutes in split_by_slot(start, end, slots).items():
                by_part[name] += float(h["viewing_hours"]) * minutes / total
            if start.weekday() >= 5:
                weekend += 1
                peak += prime is not None and prime["from"] <= start.hour < prime["to"]
        hours = sum(float(h["viewing_hours"]) for h in mine)
        last = datetime.fromisoformat(mine[-1]["date"]).date() if mine else None
        rows.append({
            "title_id": tid, "title": f["title"], "year": f["year"], "genre": f["genre"], "duration_min": f["duration_min"], "theme": f["theme"], "in_plan": f["in_plan"],
            "airings": str(len(mine)), "hours": f"{hours:.1f}", "avg_hours_per_airing": f"{hours / len(mine):.1f}" if mine else "",
            "first_aired": mine[0]["date"] if mine else "", "last_aired": mine[-1]["date"] if mine else "",
            "days_since": str((as_of - last).days) if last else "",
            "weekday_airings": str(len(mine) - weekend), "weekend_airings": str(weekend), "weekend_peak_airings": str(peak),
            "best_daypart": max(by_part, key=lambda k: by_part[k]) if by_part else "",
        })  # fmt: skip
    return rows


def film_record(rows: list[dict[str, str]], title_id: str) -> dict[str, str] | None:
    """The record of one film, or None when the film is not in the channel's usable films."""
    return next((r for r in rows if r["title_id"] == title_id), None)


def fresh_films(
    rows: list[dict[str, str]], days: int, theme: str | None = None
) -> list[dict[str, str]]:
    """Films not aired for at least `days` days (a film that never aired counts), best average hours per airing first."""
    out = [
        r
        for r in rows
        if (not r["days_since"] or int(r["days_since"]) >= days)
        and (theme is None or r["theme"] == theme)
    ]
    return sorted(
        out, key=lambda r: (-float(r["avg_hours_per_airing"] or 0), r["title_id"])
    )


def main(
    channel: str, src: Path = DATA / "in", out: Path = DATA / "output"
) -> list[dict[str, str]]:
    as_of = date.fromisoformat(
        json.loads((src / "meta.json").read_text(encoding="utf-8"))["as_of_date"]
    )
    demand = json.loads(
        (setting_file(src, "time_demand.json")).read_text(encoding="utf-8")
    )
    slots = [
        {"name": p["name"], "from": p["from"], "to": p["to"]}
        for p in demand["dayparts"]
    ]
    films = {
        r["title_id"]: r
        for r in read(stage_path(out, f"{channel}_schedule_pool_stage6.csv"))
        if r["kind"] == "film"
    }
    history = [
        h
        for h in read(src / "channel/telecast_history.csv")
        if h["channel_id"] == channel
    ]
    rows = track_record(films, history, slots, as_of)
    with (stage_path(out, f"{channel}_film_track_record_stage6.csv")).open(
        "w", encoding="utf-8", newline=""
    ) as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    ap.add_argument("--channel", nargs="+", help=CHANNEL_HELP)
    for cid in pick(ap.parse_args().channel):
        result = main(cid)
        aired = [r for r in result if r["airings"] != "0"]
        print(
            f"{cid}: {len(result)} usable films, {len(aired)} aired in the history, {len(result) - len(aired)} never aired -> out/{cid}_film_track_record_stage6.csv"
        )
        for days in (7, 14, 21, 28):
            print(
                f"  not aired for {days:2d} days or more: {len(fresh_films(result, days))} films"
            )
