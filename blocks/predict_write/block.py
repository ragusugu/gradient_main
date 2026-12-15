"""predict_write: one CSV for each channel, in the run's predict/ folder, and the figures of the run."""

from __future__ import annotations

import csv
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from contract.block import Block, BlockContext, BlockResult

ROOT = Path(__file__).resolve().parents[2]
COLUMNS = [
    "event_id",
    "event",
    "kind",
    "date",
    "days_ahead",
    "launch_week",
    "theme",
    "in_plan",
    "hours_held",
    "source",
    "why",
    "films",
]


class Row(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: str
    event: str
    kind: str
    date: str
    days_ahead: str
    launch_week: str
    theme: str
    in_plan: str
    hours_held: str
    source: str
    why: str
    films: str = ""


class ChannelRows(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channel_id: str
    rows: list[Row]


class WriteInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workspace: str
    rows: list[ChannelRows]


class WriteOutput(BaseModel):
    workspace: str
    channels: list[str]
    summary: str
    files: list[str]


class PredictWrite(Block[WriteInput, WriteOutput]):
    name = "predict_write"
    input_model = WriteInput
    output_model = WriteOutput

    def run(self, inputs: WriteInput, ctx: BlockContext) -> BlockResult[WriteOutput]:
        run = (ROOT / inputs.workspace).resolve()
        if not (run == ROOT / "runs" or ROOT / "runs" in run.parents):
            raise ValueError(f"{inputs.workspace} is outside runs/")
        dest = run / "predict"
        dest.mkdir(parents=True, exist_ok=True)
        files = []
        for ch in inputs.rows:
            with (dest / f"{ch.channel_id}_event_themes_predict.csv").open(
                "w", encoding="utf-8", newline=""
            ) as f:
                w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
                w.writeheader()
                w.writerows(r.model_dump() for r in ch.rows)
            files.append(f"predict/{ch.channel_id}_event_themes_predict.csv")
        total = sum(len(c.rows) for c in inputs.rows)
        planned = sum(r.in_plan == "yes" for c in inputs.rows for r in c.rows)
        summary = f"{total} event-theme rows for {len(files)} channels, {planned} on themes the channel already plans"
        ctx.note(summary)
        return ctx.result(
            WriteOutput(
                workspace=inputs.workspace,
                channels=[c.channel_id for c in inputs.rows],
                summary=summary,
                files=files,
            )
        )
