"""Writes five invented FAST channels that are already on air, as constant data: data/out/constant/channels.csv
and channel_titles.csv (which archive titles each channel carries).

The channel's name, description, language, genres, age group and launch date are invented. Every figure is worked out
from the dataset's own CSV files for the last full month before as_of_date, with the formulas of the money check:
  viewing hours   = the channel's titles' viewing_hours in that month (viewing_monthly.csv)
  most viewed     = the title (a drama counts as one title) with the most hours
  revenue         = hours x impressions_per_viewing_hour x fill rate x CPM / 1000, the genre's latest fill rate and CPM
  cost            = stream_cost_per_channel_day x days in the month
  last profit     = revenue - cost
A channel already on air has its titles prepared, so there is no preparation cost.

    python data/channels_gen.py [--out data/out] [--seed 42]
"""

from __future__ import annotations

import argparse
import calendar
import csv
import json
import random
from collections import defaultdict
from datetime import date
from pathlib import Path

# id, name, description, language, genres, age group, launched
CHANNELS = [
    ("FC01", "Kollywood Classics", "Tamil films and dramas from the 1990s and 2000s, for the whole family.", "ta", ["drama", "family"], "All ages", "2024-03-15"),
    ("FC02", "Telugu Action Zone", "Fast Telugu action and crime films, one gripping story after another.", "te", ["action", "crime"], "16+", "2024-08-01"),
    ("FC03", "Family Time", "Gentle family stories and festival favourites in Hindi.", "hi", ["family", "comedy"], "All ages", "2023-11-20"),
    ("FC04", "Laugh Track", "Comedies of mistaken identity, weddings and village feuds in Malayalam.", "ml", ["comedy"], "12+", "2025-01-10"),
    ("FC05", "Music Mela", "Concert, folk and film-music stories in Kannada.", "kn", ["music", "drama"], "All ages", "2025-05-05"),
]  # fmt: skip
PICK_FILMS, PICK_SERIES = 28, 3


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write(path: Path, rows: list[dict[str, object]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main(out: Path, seed: int) -> None:
    constant = out / "constant" if (out / "constant").is_dir() else out
    meta = json.loads((out / "meta.json").read_text(encoding="utf-8"))
    as_of = date.fromisoformat(meta["as_of_date"])
    titles = read(constant / "titles_regional.csv")
    costs = {r["key"]: float(r["value"]) for r in read(constant / "costs.csv")}
    this_month = as_of.isoformat()[:7]
    hours: dict[str, dict[str, float]] = defaultdict(dict)  # month -> title -> hours
    for r in read(constant / "viewing_monthly.csv"):
        hours[r["month"]][r["title_id"]] = float(r["viewing_hours"])
    month = max(m for m in hours if m < this_month)  # the last full month
    ad: dict[str, tuple[str, float, float]] = {}
    for r in read(constant / "ad_demand_weekly.csv"):
        if (
            r["territory"] == "IN"
            and r["week"] <= as_of.isoformat()
            and (r["genre"] not in ad or r["week"] > ad[r["genre"]][0])
        ):
            ad[r["genre"]] = (r["week"], float(r["fill_rate"]), float(r["cpm"]))
    days = calendar.monthrange(int(month[:4]), int(month[5:]))[1]
    rng = random.Random(seed)

    channels, links = [], []
    for cid, name, text, lang, genres, age, launched in CHANNELS:
        pool = [t for t in titles if t["language"] == lang and t["genre"] in genres]
        films = sorted(
            (t for t in pool if t["kind"] == "film"), key=lambda t: t["title_id"]
        )
        series: dict[str, list[dict[str, str]]] = defaultdict(list)
        for t in pool:
            if t["kind"] != "film":
                series[t["series_id"]].append(t)
        chosen = rng.sample(films, min(PICK_FILMS, len(films)))
        shows = rng.sample(sorted(series), min(PICK_SERIES, len(series)))
        units: dict[str, tuple[str, list[dict[str, str]]]] = {
            t["title_id"]: (t["title"], [t]) for t in chosen
        }
        for s in shows:
            units[s] = (series[s][0]["title"].rsplit(" Ep ", 1)[0], series[s])
        total, revenue = 0.0, 0.0
        best = ("", 0.0)
        for label, members in units.values():
            h = sum(hours[month].get(t["title_id"], 0.0) for t in members)
            total += h
            for t in members:
                _, fill, cpm = ad[t["genre"]]
                revenue += (
                    hours[month].get(t["title_id"], 0.0)
                    * costs["impressions_per_viewing_hour"]
                    * fill
                    * cpm
                    / 1000
                )
                links.append({"channel_id": cid, "title_id": t["title_id"]})
            if h > best[1]:
                best = (label, h)
        cost = costs["stream_cost_per_channel_day"] * days
        channels.append({
            "channel_id": cid, "name": name, "description": text, "language": lang, "genres": "|".join(genres), "age_group": age,
            "launched": launched, "titles": sum(len(m) for _, m in units.values()), "month": month, "viewing_hours": round(total, 1),
            "most_viewed": best[0], "most_viewed_hours": round(best[1], 1), "revenue_usd": round(revenue, 2), "cost_usd": round(cost, 2),
            "last_profit_usd": round(revenue - cost, 2),
        })  # fmt: skip
    write(constant / "channels.csv", channels)
    write(constant / "channel_titles.csv", links)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    ap.add_argument("--out", type=Path, default=Path("data/out"))
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    main(a.out, a.seed)
