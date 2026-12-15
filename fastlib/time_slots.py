"""Stage 4: which time slot of the day has the most viewing hours for movies and for episodes, channel by channel, as JSON.

The slots are the dayparts of in/time_demand.json (common to every channel). Every airing of a channel in
in/channel/telecast_history.csv is split over the slots by its minutes, and its viewing hours are shared out in the same
proportion. For each channel, and for films and episodes separately, each slot gets:
  hours, share of the channel's hours, airings (airings with minutes in the slot), average hours per airing, top title, top genre
and the slots are ranked, best first. The same ranking is given for weekdays and weekends.
Writes out/<channel>_time_slots_stage4.json for each channel asked for. The viewing hours are simulated (see channel_telecast.py).

    python tests/code-test/time_slots.py [--channel FC01 [FC02 ...] | --channel all]
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

from fastlib.channels import CHANNEL_HELP, pick
from fastlib.paths import setting_file
from fastlib.stages import stage_path

HERE = Path(__file__).parent
DATA = HERE.parent / "data" / "out"
KINDS = {"film": "movies", "episode": "episodes"}


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def span(row: dict[str, str]) -> tuple[datetime, datetime]:
    """Start and end of an airing; an end earlier than the start is after midnight."""
    day = datetime.fromisoformat(row["date"])
    start = day + timedelta(hours=int(row["start"][:2]), minutes=int(row["start"][3:]))
    end = day + timedelta(hours=int(row["end"][:2]), minutes=int(row["end"][3:]))
    return start, end if end > start else end + timedelta(days=1)


def split_by_slot(
    start: datetime, end: datetime, slots: list[dict]
) -> dict[str, float]:
    """Minutes of the airing in each slot (a slot is whole hours, from <= hour < to)."""
    minutes: dict[str, float] = defaultdict(float)
    clock = start
    while clock < end:
        edge = min(
            end, (clock + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
        )
        name = next(s["name"] for s in slots if s["from"] <= clock.hour < s["to"])
        minutes[name] += (edge - clock).total_seconds() / 60
        clock = edge
    return minutes


def analyse(history: list[dict[str, str]], slots: list[dict]) -> dict[str, dict]:
    """Per kind (movies, episodes): the ranking of the slots overall, on weekdays and at weekends."""
    cells: dict[tuple[str, str, str], dict] = {}  # (kind, daytype, slot) -> totals

    def cell(kind: str, daytype: str, slot: str) -> dict:
        return cells.setdefault(
            (kind, daytype, slot),
            {
                "hours": 0.0,
                "airings": 0,
                "titles": defaultdict(float),
                "genres": defaultdict(float),
            },
        )

    for row in history:
        kind = KINDS[row["kind"]]
        start, end = span(row)
        total = (end - start).total_seconds() / 60
        daytype = "weekend" if start.weekday() >= 5 else "weekday"
        for slot, minutes in split_by_slot(start, end, slots).items():
            hours = float(row["viewing_hours"]) * minutes / total
            for dt in ("all", daytype):
                c = cell(kind, dt, slot)
                c["hours"] += hours
                c["airings"] += 1
                c["titles"][row["title"]] += hours
                c["genres"][row["genre"]] += hours
    result: dict[str, dict] = {}
    for kind in KINDS.values():
        result[kind] = {}
        for daytype in ("all", "weekday", "weekend"):
            total = sum(
                cells[k]["hours"] for k in cells if k[0] == kind and k[1] == daytype
            )
            ranking = []
            for s in slots:
                c = cells.get((kind, daytype, s["name"]))
                if c:
                    ranking.append({
                        "slot": s["name"], "from": s["from"], "to": s["to"], "hours": round(c["hours"], 1), "share_percent": round(100 * c["hours"] / total, 1) if total else 0.0,
                        "airings": c["airings"], "avg_hours_per_airing": round(c["hours"] / c["airings"], 1),
                        "top_title": max(c["titles"], key=lambda k: c["titles"][k]), "top_genre": max(c["genres"], key=lambda k: c["genres"][k]),
                    })  # fmt: skip
            ranking.sort(key=lambda r: -r["hours"])
            result[kind][daytype] = {
                "best_slot": ranking[0]["slot"] if ranking else None,
                "total_hours": round(total, 1),
                "ranking": ranking,
            }
    return result


def main(
    channels: list[str], src: Path = DATA / "in", out: Path = DATA / "output"
) -> dict[str, dict]:
    """Writes one JSON file per channel and returns what it wrote, by channel id."""
    demand = json.loads(
        (setting_file(src, "time_demand.json")).read_text(encoding="utf-8")
    )
    slots = [
        {"name": p["name"], "from": p["from"], "to": p["to"]}
        for p in demand["dayparts"]
    ]
    info = {c["channel_id"]: c for c in read(src / "channel/channels.csv")}
    history: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in read(src / "channel/telecast_history.csv"):
        history[r["channel_id"]].append(r)
    wanted = list(info) if channels == ["all"] else channels
    out.mkdir(parents=True, exist_ok=True)
    written: dict[str, dict] = {}
    for cid in wanted:
        if cid not in info or not history[cid]:
            raise SystemExit(f"no telecast history for channel {cid}")
        days = sorted({r["date"] for r in history[cid]})
        doc = {
            "channel_id": cid, "name": info[cid]["name"], "language": info[cid]["language_name"], "state": info[cid]["state"],
            "period": {"from": days[0], "to": days[-1], "days": len(days)}, "slots": slots,
            "notes": "Viewing hours are simulated, with a dummy time-of-day demand (in/time_demand.json) common to every channel.",
        } | analyse(history[cid], slots)  # fmt: skip
        (stage_path(out, f"{cid}_time_slots_stage4.json")).write_text(
            json.dumps(doc, indent=2) + "\n", encoding="utf-8"
        )
        written[cid] = doc
    return written


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    ap.add_argument("--channel", nargs="+", help=CHANNEL_HELP)
    for cid, doc in main(pick(ap.parse_args().channel)).items():
        movies, episodes = doc["movies"]["all"], doc["episodes"]["all"]
        print(
            f"{cid} {doc['name']}: movies best {movies['best_slot']} ({movies['ranking'][0]['share_percent']}%), episodes best {episodes['best_slot']} ({episodes['ranking'][0]['share_percent'] if episodes['ranking'] else '-'}%) -> out/{cid}_time_slots_stage4.json"
        )
