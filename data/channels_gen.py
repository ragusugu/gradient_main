"""Writes five invented FAST channels that are already on air, as constant data: data/out/constant/channels.csv
and channel_titles.csv (which archive titles each channel carries).

The channel's name, description, language, genres, age group and launch date are invented. Every figure is worked out
from the dataset's own CSV files for the last full month before as_of_date, with the formulas of the money check:
  viewing hours   = the channel's titles' viewing_hours in that month (viewing_monthly.csv)
  most viewed     = the title (a drama counts as one title) with the most hours
  most viewed theme = the trend theme (output/trend_themes.csv) that title matches best, by scout/theme_match.py
  latest movie    = the channel's newest film by release year, with its hours that month
  trending topics = the Tamil trend topics of the channel's genres (output/topics.csv, top_trends.csv), best score first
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
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scout.theme_match import MIN_SCORE, score  # noqa: E402

LANGUAGES = (
    "ta",
    "te",
    "ml",
    "kn",
)  # Tamil, Telugu, Malayalam and Kannada; add a code (and its row in BRANDS) for another language

# code -> (language name, film-industry name used in channel names, the state each of its five channels serves)
BRANDS = {
    "ta": ("Tamil", "Kollywood", ["IN-TN"] * 5),
    "te": ("Telugu", "Tollywood", ["IN-AP", "IN-TG", "IN-AP", "IN-TG", "IN-AP"]),
    "ml": ("Malayalam", "Mollywood", ["IN-KL"] * 5),
    "kn": ("Kannada", "Sandalwood", ["IN-KA"] * 5),
}
# channel name, what it plays, genres, age group (the same five styles in every language)
STYLES = [
    (
        "Classics",
        "{lang} films and family dramas from the 1990s and 2000s.",
        ["drama", "family"],
        "All ages",
    ),
    (
        "Action Zone",
        "Fast {lang} action and crime films, one gripping story after another.",
        ["action", "crime"],
        "16+",
    ),
    (
        "Comedy Club",
        "{lang} comedies of mistaken identity, weddings and village feuds.",
        ["comedy"],
        "12+",
    ),
    (
        "Music Mela",
        "Concert, folk and film-music stories in {lang}.",
        ["music", "drama"],
        "All ages",
    ),
    (
        "Night Shift",
        "{lang} horror and science-fiction films for late evenings.",
        ["horror", "sci-fi"],
        "18+",
    ),
]
# id, name, description, language, state, genres, age group, launched
CHANNELS = [
    (
        f"FC{n:02d}",
        f"{brand} {style}",
        text.format(lang=name),
        code,
        states[i],
        genres,
        age,
        f"{2023 + (n % 3)}-{1 + (n * 5) % 12:02d}-{1 + (n * 7) % 28:02d}",
    )
    for n, (code, (name, brand, states), i, (style, text, genres, age)) in enumerate(
        ((c, b, i, st) for c, b in BRANDS.items() for i, st in enumerate(STYLES)),
        start=1,
    )
]
PICK_FILMS, PICK_SERIES = 28, 3


def read(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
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
    output = out / "output" if (out / "output").is_dir() else out
    themes = [t for t in read(output / "trend_themes.csv") if t.get("description")]
    topic_genre = {r["topic"]: r["genre"] for r in read(output / "topics.csv")}
    trends = read(output / "top_trends.csv")

    channels, links = [], []
    for cid, name, text, lang, state, genres, age, launched in CHANNELS:
        if lang not in LANGUAGES:
            continue
        pool = [
            t
            for t in titles
            if t["language"] == lang
            and t["production_state"] == state
            and t["genre"] in genres
        ]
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
        best: tuple[str, float, dict[str, str] | None] = ("", 0.0, None)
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
                best = (label, h, members[0])
        cost = costs["stream_cost_per_channel_day"] * days
        scored = (
            [(score(th, best[2], best[2]["genre"])[0], th["theme"]) for th in themes]
            if best[2]
            else []
        )
        top_theme = max(scored, default=(0, ""))
        films_on_air = [t for t in chosen]
        newest = max(
            films_on_air,
            key=lambda t: (int(t["release_year"]), t["title_id"]),
            default=None,
        )
        trending = sorted(
            (
                r
                for r in trends
                if r["language"] == lang and topic_genre.get(r["topic"]) in genres
            ),
            key=lambda r: -float(r["trend_score"]),
        )[:3]
        channels.append({
            "channel_id": cid, "name": name, "description": text, "language": lang, "language_name": BRANDS[lang][0], "state": state, "genres": "|".join(genres), "age_group": age,
            "launched": launched, "titles": sum(len(m) for _, m in units.values()), "month": month, "viewing_hours": round(total, 1),
            "most_viewed": best[0], "most_viewed_hours": round(best[1], 1),
            "most_viewed_theme": top_theme[1] if top_theme[0] >= MIN_SCORE else "",
            "latest_movie": newest["title"] if newest else "", "latest_movie_year": newest["release_year"] if newest else "",
            "latest_movie_hours": round(hours[month].get(newest["title_id"], 0.0), 1) if newest else 0,
            "trending_topics": "; ".join(f"{r['topic']} ({r['trend_score']})" for r in trending), "revenue_usd": round(revenue, 2), "cost_usd": round(cost, 2),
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
