"""predict_find_events: the coming festivals, ceremonies and national days of each channel.

Starts the run: makes the run's own folder from a finished FAST workspace (its input, with this run's settings written into it), then
keeps, for each channel of the chosen language, the calendar events of its language and state that fall in the look-ahead window.
"""

from __future__ import annotations

import csv
import json
from datetime import date, timedelta
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from contract.block import Block, BlockContext, BlockResult

from .channels import pick
from .paths import setting_file
from .settings import DEFAULTS, VARIABLES, Settings
from .workspace import apply_settings, new_workspace

ROOT = Path(__file__).resolve().parents[2]
EVENTS = (
    ROOT / "data/out/predict/events.csv"
)  # built by predict_build_events from calendar/festivals.csv

LAUNCH_OFFSET_DAYS = 7  # the launch week starts this many days after as_of_date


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


class FindEventsInput(BaseModel):
    """No inputs: this block starts the chain."""

    model_config = ConfigDict(extra="forbid")


class FindEventsOutput(BaseModel):
    workspace: str
    source: str
    first_day: str
    channels: list[str]
    events: list[ChannelEvents]
    summary: str


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def upcoming(
    events: list[dict[str, str]], channel: dict[str, str], start: date, weeks: int
) -> list[dict[str, str]]:
    """The events of the channel's language and state whose first day is in [start, start + weeks)."""
    end = start + timedelta(weeks=weeks)
    return [
        e
        for e in events
        if e["language"] in ("all", channel["language"])
        and e["state"] in ("all", channel["state"])
        and start <= date.fromisoformat(e["date"]) < end
    ]


class PredictFindEvents(Block[FindEventsInput, FindEventsOutput]):
    name = "predict_find_events"
    input_model = FindEventsInput
    output_model = FindEventsOutput
    settings_model = Settings

    def run(
        self, inputs: FindEventsInput, ctx: BlockContext
    ) -> BlockResult[FindEventsOutput]:
        s = Settings.model_validate(ctx.settings)
        values = s.model_dump()
        source = (ROOT / values["source"]).resolve()
        if not (source / "in").is_dir() or not (source / "output").is_dir():
            raise FileNotFoundError(
                f"{values['source']} has no in/ and out/: choose a FAST workspace"
            )
        if source != ROOT / "data" / "out" and ROOT / "runs" not in source.parents:
            raise ValueError(
                f"{values['source']} is neither data/out nor a run under runs/"
            )
        # the run's own copy of the input, with this run's settings written into it; the source stays as it is
        run = new_workspace(values["run_dir"], f"{values['source']}/in")
        apply_settings(run, values, VARIABLES, DEFAULTS)
        src = run / "in"
        as_of = date.fromisoformat(
            json.loads((src / "meta.json").read_text(encoding="utf-8"))["as_of_date"]
        )
        first_day = as_of + timedelta(days=LAUNCH_OFFSET_DAYS)
        weeks = int(
            json.loads(
                (setting_file(src, "schedule_settings.json")).read_text(
                    encoding="utf-8"
                )
            )["event_lookahead_weeks"]
        )
        calendar = read(EVENTS)
        channels = pick(None, src)
        info = {c["channel_id"]: c for c in read(src / "channel/channels.csv")}
        found = [
            ChannelEvents(
                channel_id=cid,
                events=[
                    Event(**{k: e[k] for k in Event.model_fields})
                    for e in upcoming(calendar, info[cid], first_day, weeks)
                ],
            )
            for cid in channels
        ]
        summary = f"{sum(len(c.events) for c in found)} events ahead for {len(channels)} channels, from {first_day} for {weeks} weeks"
        ctx.note(summary)
        return ctx.result(
            FindEventsOutput(
                workspace=str(run.relative_to(ROOT)),
                source=values["source"],
                first_day=str(first_day),
                channels=channels,
                events=found,
                summary=summary,
            )
        )
