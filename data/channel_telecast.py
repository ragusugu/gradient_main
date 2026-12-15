"""Makes the last two weeks of telecast history of every channel, and puts each channel's best movie, episode and theme into
in/channel/channels.csv.

Telecast history (in/channel/telecast_history.csv) is simulated, because the data has no real airing log. Each channel plays the
titles it can carry (channel_rules.py: language, state and genre) round the clock for the 42 days (six weeks) up to as_of_date
(in/meta.json), and the rotation is not a fixed loop: every film and every series gets a popularity (its last full month's
viewing hours x a random factor, and one in four is "resting" and hardly plays), the next item is drawn by that popularity, a
title never restarts within 24 hours and a series plays its episodes in order. So some films air often, some once, some never.
A dummy time-of-day demand common to every channel (in/time_demand.json) makes an airing in a busy daypart, or at a weekend, count
for more hours than the same title in a quiet one; with no demand file every hour of the day counts the same.
An airing's viewing hours are the title's viewing hours of the last full month x 42 / 30 / BASE_PLAYS x that demand, with +-10%
(seeded), so a title that plays more often gets more hours in all.

From the history, per channel, it prints the film and the episode with the most viewing hours in the two weeks and the theme
whose titles (out/theme_movies_stage3.csv, best_theme = yes) got the most hours. No column is added to in/channel/channels.csv; only
a blank `most_viewed_theme` is filled with that theme. Safe to run twice.

    python tests/code-test/channel_telecast.py
"""

from __future__ import annotations

import csv
import json
import random
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from blocks.fast_filter_themes.paths import setting_file
from blocks.fast_launch_request.stages import stage_path
from blocks.fast_rights_split.channel_rules import eligible

HERE = Path(__file__).parent
DATA = HERE.parent / "data" / "out"
DAYS = 42
BASE_PLAYS = (
    2.5  # how often a title plays in the period when it is neither pushed nor held back
)
SPREAD = 1.0  # spread of the random popularity factor (log-normal sigma)
RESTING_SHARE, RESTING_FACTOR = (
    0.25,
    0.05,
)  # a quarter of the titles are out of rotation for the period
HISTORY_COLUMNS = [
    "channel_id",
    "date",
    "start",
    "end",
    "title_id",
    "title",
    "kind",
    "series_id",
    "episode_no",
    "genre",
    "duration_min",
    "viewing_hours",
]


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def hourly_weights(demand: dict, kind: str) -> list[float]:
    """The 24 demand weights of a kind (film or episode), from the dayparts of time_demand.json."""
    weights = [1.0] * 24
    for part in demand["dayparts"]:
        for h in range(part["from"], part["to"]):
            weights[h] = float(part[kind])
    return weights


def demand_factor(
    demand: dict | None, kind: str, start: datetime, stop: datetime
) -> float:
    """How much more (or less) than an average hour the airing is watched: the minutes of the airing weighted by their hour's
    demand, divided by the day's mean weight, times the weekend multiplier on Saturday and Sunday."""
    if demand is None:
        return 1.0
    key = "film" if kind == "film" else "episode"
    weights = hourly_weights(demand, key)
    minutes = max((stop - start).total_seconds() / 60, 1.0)
    total, clock = 0.0, start
    while clock < stop:
        edge = min(
            stop,
            (clock + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0),
        )
        total += weights[clock.hour] * (edge - clock).total_seconds() / 60
        clock = edge
    weekend = demand["weekend_multiplier"][key] if start.weekday() >= 5 else 1.0
    return total / minutes / (sum(weights) / 24) * weekend


def telecast(
    channel_titles: list[dict[str, str]],
    monthly: dict[str, float],
    as_of: date,
    seed: int,
    demand: dict | None = None,
) -> list[dict[str, object]]:
    """One channel's airings of the last DAYS days, drawn by popularity, and their viewing hours."""
    if not channel_titles:
        return []
    rng = random.Random(seed)
    series: dict[str, list[dict[str, str]]] = defaultdict(list)
    units: list[
        list[dict[str, str]]
    ] = []  # a film is a unit of one title, a series a unit of its episodes in order
    for t in channel_titles:
        if t["kind"] == "film":
            units.append([t])
        else:
            series[t["series_id"]].append(t)
    units += [
        sorted(eps, key=lambda e: int(e["episode_no"] or 0)) for eps in series.values()
    ]
    popularity = [
        (sum(monthly.get(t["title_id"], 0.0) for t in u) / len(u) + 1)
        * rng.lognormvariate(0, SPREAD)
        * (RESTING_FACTOR if rng.random() < RESTING_SHARE else 1.0)
        for u in units
    ]
    next_ep = [0] * len(units)
    ended: dict[str, datetime] = {}  # when a title last went off air
    start = datetime.combine(as_of - timedelta(days=DAYS - 1), datetime.min.time())
    end = start + timedelta(days=DAYS)
    airings, clock = [], start
    while clock < end:
        for _ in range(
            30
        ):  # a title must not restart within 24 hours; after 30 tries any unit will do
            k = rng.choices(range(len(units)), weights=popularity)[0]
            t = units[k][next_ep[k] % len(units[k])]
            if t["title_id"] not in ended or clock - ended[t["title_id"]] >= timedelta(
                hours=24
            ):
                break
        next_ep[k] += 1
        stop = min(clock + timedelta(minutes=float(t["duration_min"])), end)
        airings.append((t, clock, stop))
        ended[t["title_id"]] = stop
        clock = stop
    return [
        {
            "date": a.date().isoformat(),
            "start": a.strftime("%H:%M"),
            "end": b.strftime("%H:%M"),
            "title_id": t["title_id"],
            "title": t["title"],
            "kind": t["kind"],
            "series_id": t["series_id"],
            "episode_no": t["episode_no"],
            "genre": t["genre"],
            "duration_min": t["duration_min"],
            "viewing_hours": round(
                monthly.get(t["title_id"], 0.0)
                * DAYS
                / 30
                / BASE_PLAYS
                * demand_factor(demand, t["kind"], a, b)
                * rng.uniform(0.9, 1.1),
                1,
            ),
        }
        for t, a, b in airings
    ]


def best(history: list[dict[str, object]], pick) -> tuple[str, float]:
    """The title (with its summed viewing hours) with the most hours among the airings `pick` accepts."""
    hours: dict[str, float] = defaultdict(float)
    names: dict[str, str] = {}
    for h in history:
        if pick(h):
            hours[str(h["title_id"])] += float(str(h["viewing_hours"]))
            names[str(h["title_id"])] = str(h["title"])
    if not hours:
        return "", 0.0
    tid = max(hours, key=lambda k: hours[k])
    return names[tid], round(hours[tid], 1)


def main(
    src: Path = DATA / "in", out: Path = DATA / "output"
) -> list[tuple[str, str, tuple[str, float], tuple[str, float], str]]:
    as_of = date.fromisoformat(
        json.loads((src / "meta.json").read_text(encoding="utf-8"))["as_of_date"]
    )
    channels = read(src / "channel/channels.csv")
    titles = {t["title_id"]: t for t in read(src / "titles_regional.csv")}
    links = {
        c["channel_id"]: [t for t in titles.values() if eligible(c, t)]
        for c in channels
    }
    last_month = max(
        r["month"]
        for r in read(src / "viewing_monthly.csv")
        if r["month"] < as_of.isoformat()[:7]
    )
    monthly = {
        r["title_id"]: float(r["viewing_hours"])
        for r in read(src / "viewing_monthly.csv")
        if r["month"] == last_month
    }
    theme_of = {
        r["title_id"]: r["theme"]
        for r in read(stage_path(out, "theme_movies_stage3.csv"))
        if r["best_theme"] == "yes"
    }

    demand_file = setting_file(src, "time_demand.json")
    demand = (
        json.loads(demand_file.read_text(encoding="utf-8"))
        if demand_file.exists()
        else None
    )
    history: list[dict[str, object]] = []
    tops: list[tuple[str, str, tuple[str, float], tuple[str, float], str]] = []
    for n, ch in enumerate(channels):
        mine = telecast(
            links[ch["channel_id"]], monthly, as_of, seed=42 + n, demand=demand
        )
        history += [{"channel_id": ch["channel_id"]} | h for h in mine]
        movie = best(mine, lambda h: h["kind"] == "film")
        episode = best(mine, lambda h: h["kind"] == "episode")
        by_theme: dict[str, float] = defaultdict(float)
        for h in mine:
            if str(h["title_id"]) in theme_of:
                by_theme[theme_of[str(h["title_id"])]] += float(str(h["viewing_hours"]))
        top_theme = max(by_theme, key=lambda k: by_theme[k]) if by_theme else ""
        tops.append((ch["channel_id"], ch["name"], movie, episode, top_theme))
        if not ch["most_viewed_theme"]:
            ch["most_viewed_theme"] = top_theme
    with (src / "channel/telecast_history.csv").open(
        "w", encoding="utf-8", newline=""
    ) as f:
        w = csv.DictWriter(f, fieldnames=HISTORY_COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(history)
    head = list(channels[0])
    with (src / "channel/channels.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=head, lineterminator="\n")
        w.writeheader()
        w.writerows(channels)
    return tops


if __name__ == "__main__":
    for cid, name, movie, episode, theme in main():
        print(
            f"{cid} {name:26} movie {movie[0][:20]:20} {movie[1]:>9}  episode {episode[0][:22]:22} {episode[1]:>9}  theme {theme or '-'}"
        )
