"""predict_find_films: for an actor's birthday or death anniversary, the films of that actor a channel holds.

The film's theme is the one its description earned in the FAST run (stage 6 pool), so the films come grouped by what they are about.
Only events named "<actor> birthday" or "<actor> death anniversary" are looked at; the actor is found in the cast of the archive.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from contract.block import Block, BlockContext, BlockResult

ROOT = Path(__file__).resolve().parents[2]
from fastlib.stages import stage_path  # noqa: E402

ACTOR_EVENT = re.compile(r"^(?P<actor>.+) (?P<what>birthday|death anniversary)$")


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: str
    date: str
    name: str
    kind: str
    language: str
    state: str
    suggested_note: str


class ChannelEvents(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channel_id: str
    events: list[Event]


class Film(BaseModel):
    title_id: str
    title: str
    year: str
    theme: str


class EventFilms(BaseModel):
    event_id: str
    actor: str
    what: str
    films: list[Film]


class ChannelFilms(BaseModel):
    channel_id: str
    events: list[EventFilms]


class FindFilmsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workspace: str
    source: str
    events: list[ChannelEvents]


class FindFilmsOutput(BaseModel):
    films: list[ChannelFilms]
    summary: str


def read(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


class PredictFindFilms(Block[FindFilmsInput, FindFilmsOutput]):
    name = "predict_find_films"
    input_model = FindFilmsInput
    output_model = FindFilmsOutput

    def run(
        self, inputs: FindFilmsInput, ctx: BlockContext
    ) -> BlockResult[FindFilmsOutput]:
        cast = {
            r["title_id"]: r["cast"].split("|")
            for r in read(ROOT / inputs.workspace / "in/titles_regional.csv")
        }
        result, found = [], 0
        for ch in inputs.events:
            pool = read(
                stage_path(
                    ROOT / inputs.source / "output",
                    f"{ch.channel_id}_schedule_pool_stage6.csv",
                )
            )
            per_event = []
            for e in ch.events:
                m = ACTOR_EVENT.match(e.name)
                if not m:
                    continue
                films = sorted(
                    (
                        Film(
                            title_id=r["title_id"],
                            title=r["title"],
                            year=r["year"],
                            theme=r["theme"],
                        )
                        for r in pool
                        if m["actor"] in cast.get(r["title_id"], [])
                    ),
                    key=lambda f: (f.year, f.title),
                )
                found += len(films)
                per_event.append(
                    EventFilms(
                        event_id=e.event_id,
                        actor=m["actor"],
                        what=m["what"],
                        films=films,
                    )
                )
            result.append(ChannelFilms(channel_id=ch.channel_id, events=per_event))
        summary = f"{found} films of the actors named by the events"
        ctx.note(summary)
        return ctx.result(FindFilmsOutput(films=result, summary=summary))
