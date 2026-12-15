"""Calendar themes: the festivals, ceremonies and national days of data/out/predict/events.csv, as themes for stage 1.

The theme is the event's `kind` (festival, ceremony, national). One row for each kind that has an event in the look-ahead window
(`event_lookahead_weeks` from the launch week), with the columns of trend/trend_themes.csv and two more:
  source    event    an event of that kind starts within `event_near_days` of the launch week (a known, near date)
            predict  its events are all further ahead (a theme to prepare for)
            trends   (not here) the rows of trend_themes.csv
  windows   the dates the theme is live: each event's dates, starting `event_lead_days` before it (a lead-up), as `from..to; from..to`
The score is dummy: 70 for event, 50 for predict. Event rows are ranked after the trend rows. Stage 6 uses a calendar theme only in a week that
touches a window of an event of the channel's own language and state (`live_kinds`). All channels share these rows; the title rights and the channel rules sort out who may air what.
"""

from __future__ import annotations

import csv
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
EVENTS = (
    HERE.parent / "data/out/predict/events.csv"
)  # built by the Predict pipeline from FESTIVALS
FESTIVALS = HERE.parent / "data/out/calendar/festivals.csv"  # the table you edit
TREND = (
    HERE.parent / "data/out/trend"
)  # theme_mapping.csv, trend_themes.csv, trends.csv
SCORES = {"event": 70.0, "predict": 50.0}


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def calendar_rows(
    events: list[dict[str, str]],
    first_day: date,
    weeks: int,
    near_days: int,
    lead_days: int,
    first_rank: int,
) -> list[dict[str, str]]:
    """Theme rows (trend_themes.csv columns + source + windows), one for each event kind in the window."""
    end = first_day + timedelta(weeks=weeks)
    by_kind: dict[str, list[dict[str, str]]] = {}
    for e in sorted(events, key=lambda e: e["date"]):
        if first_day <= date.fromisoformat(e["date"]) < end:
            by_kind.setdefault(e["kind"], []).append(e)
    rows = []
    for i, (kind, evs) in enumerate(
        sorted(by_kind.items(), key=lambda kv: kv[1][0]["date"])
    ):
        near = any(
            date.fromisoformat(e["date"]) < first_day + timedelta(days=near_days)
            for e in evs
        )
        source = "event" if near else "predict"
        windows = "; ".join(
            f"{date.fromisoformat(e['date']) - timedelta(days=lead_days)}..{e['end_date'] or e['date']}"
            for e in evs
        )
        rows.append({
            "rank": str(first_rank + i), "region": "all", "theme": kind,
            "description": f"Coming {kind} events: " + "; ".join(f"{e['name']} ({e['date']})" for e in evs) + ".",
            "score": str(SCORES[source]), "people": "", "origin": "calendar", "event_kinds": kind,
            "latest_event_date": evs[-1]["date"], "source": source, "windows": windows,
        })  # fmt: skip
    return rows


def live_kinds(
    events: list[dict[str, str]],
    channel: dict[str, str],
    first: date,
    last: date,
    lead_days: int,
) -> set[str]:
    """The kinds (calendar themes) with an event of the channel's language and state that is live at some day of first..last."""
    return {
        e["kind"]
        for e in events
        if e["language"] in ("all", channel["language"])
        and e["state"] in ("all", channel["state"])
        and date.fromisoformat(e["date"]) - timedelta(days=lead_days) <= last
        and date.fromisoformat(e["end_date"] or e["date"]) >= first
    }


def load(
    src: Path, first_day: date, settings: dict, first_rank: int
) -> list[dict[str, str]]:
    path = EVENTS
    if not path.exists():
        return []
    return calendar_rows(
        read(path),
        first_day,
        int(settings["event_lookahead_weeks"]),
        int(settings["event_near_days"]),
        int(settings["event_lead_days"]),
        first_rank,
    )
