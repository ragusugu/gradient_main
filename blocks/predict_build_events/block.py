"""predict_build_events: the calendar of coming events, built from the data and written as data/out/predict/events.csv.

Two parts, both from files in the data folder:
  festivals  data/out/calendar/festivals.csv expanded to the days they fall on in the coming weeks (a row has a fixed `month_day`, or a `date`);
  actor days a birthday or a death anniversary for each of the archive's most frequent Tamil Nadu actors. The days come from a seed, so the
             same seed gives the same days; the names are the archive's own (invented), so no real person gets a made-up date.
Events already past are left out. The columns are the ones the Predict and FAST pipelines read:
event_id, date, end_date, name, kind, language, state, suggested_note.
"""

from __future__ import annotations

import csv
import json
import random
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from contract.block import Block, BlockContext, BlockResult

ROOT = Path(__file__).resolve().parents[2]
COLUMNS = [
    "event_id",
    "date",
    "end_date",
    "name",
    "kind",
    "language",
    "state",
    "suggested_note",
]
LANGUAGE, STATE = "ta", "IN-TN"  # the actors are those of the Tamil Nadu archive


class Settings(BaseModel):
    data_dir: str = Field(
        default="data/out",
        description="The data folder: it holds in/ (read) and predict/ (events.csv is written).",
    )
    weeks_ahead: int = Field(
        default=52,
        ge=1,
        le=104,
        description="How many weeks after the launch week events are built for.",
    )
    actors: int = Field(
        default=24,
        ge=0,
        le=200,
        description="How many of the most frequent actors get a birthday or a death anniversary.",
    )
    seed: int = Field(
        default=42, description="The same seed gives the same actor days."
    )


class BuildInput(BaseModel):
    """No inputs: this block starts the chain."""

    model_config = ConfigDict(extra="forbid")


class BuildOutput(BaseModel):
    path: str
    rows: int
    summary: str


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def next_day(month_day: str, start: date) -> date:
    """The first date on or after `start` that falls on MM-DD."""
    month, day = (int(x) for x in month_day.split("-"))
    for year in (start.year, start.year + 1):
        d = date(year, month, day)
        if d >= start:
            return d
    raise AssertionError("unreachable")


def festival_events(
    rows: list[dict[str, str]], start: date, end: date
) -> list[dict[str, Any]]:
    found = []
    for r in rows:
        first = (
            next_day(r["month_day"], start)
            if r["month_day"]
            else date.fromisoformat(r["date"])
        )
        if start <= first <= end:
            last = first + timedelta(days=int(r["days"]) - 1)
            found.append(
                {
                    "date": first,
                    "end_date": last,
                    "name": r["name"],
                    "kind": r["kind"],
                    "language": r["language"],
                    "state": r["state"],
                    "suggested_note": r["note"],
                }
            )
    return found


def actor_events(
    titles: list[dict[str, str]], start: date, end: date, count: int, seed: int
) -> list[dict[str, Any]]:
    cast = Counter(
        a
        for t in titles
        if t["language"] == LANGUAGE and t["production_state"] == STATE
        for a in t["cast"].split("|")
    )
    found = []
    for actor, _ in sorted(cast.items(), key=lambda x: (-x[1], x[0]))[:count]:
        rng = random.Random(
            f"{seed}:{actor}"
        )  # one fixed draw per actor and seed, whatever the other actors are
        passed_away = rng.random() < 1 / 3
        day = next_day(f"{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}", start)
        if day <= end:
            found.append(
                {
                    "date": day,
                    "end_date": day,
                    "name": f"{actor} {'death anniversary' if passed_away else 'birthday'}",
                    "kind": "ceremony",
                    "language": LANGUAGE,
                    "state": STATE,
                    "suggested_note": "film tribute",
                }
            )
    return found


class PredictBuildEvents(Block[BuildInput, BuildOutput]):
    name = "predict_build_events"
    input_model = BuildInput
    output_model = BuildOutput
    settings_model = Settings

    def run(self, inputs: BuildInput, ctx: BlockContext) -> BlockResult[BuildOutput]:
        s = Settings.model_validate(ctx.settings)
        data = (ROOT / s.data_dir).resolve()
        if data != ROOT / "data" / "out" and ROOT / "data" / "out" not in data.parents:
            raise ValueError(f"{s.data_dir} is outside data/out")
        src = data / "in"
        as_of = date.fromisoformat(
            json.loads((src / "meta.json").read_text(encoding="utf-8"))["as_of_date"]
        )
        start = as_of + timedelta(days=7)  # the first day of the launch week
        end = start + timedelta(weeks=s.weeks_ahead)
        events = festival_events(read(data / "calendar/festivals.csv"), start, end)
        events += actor_events(
            read(src / "titles_regional.csv"), start, end, s.actors, s.seed
        )
        events.sort(key=lambda e: (e["date"], e["name"]))
        target = data / "predict" / "events.csv"
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
            w.writeheader()
            for i, e in enumerate(events, 1):
                w.writerow(
                    {
                        **e,
                        "event_id": f"E{i:03d}",
                        "date": e["date"].isoformat(),
                        "end_date": e["end_date"].isoformat(),
                    }
                )
        summary = f"{len(events)} events from {start} to {end}, written to {target.relative_to(ROOT)}"
        ctx.note(summary)
        return ctx.result(
            BuildOutput(
                path=str(target.relative_to(ROOT)), rows=len(events), summary=summary
            )
        )
