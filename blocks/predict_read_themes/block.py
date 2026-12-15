"""predict_read_themes: the themes each channel holds, with their hours, and which of them the channel plans.

Reads the finished FAST workspace named by the first block: each channel's stage 6 pool (its usable titles, one theme each) and
the stage 2 theme descriptions. Nothing is changed.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from contract.block import Block, BlockContext, BlockResult

from .stages import stage_path

ROOT = Path(__file__).resolve().parents[2]
TREND = ROOT / "data/out/trend"  # theme_mapping.csv: the themes' story words


class Held(BaseModel):
    model_config = ConfigDict(extra="forbid")
    theme: str
    description: str
    story_words: str
    hours: float
    planned: bool


class ChannelThemes(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channel_id: str
    themes: list[Held]


class ReadThemesInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workspace: str
    source: str
    channels: list[str]


class ReadThemesOutput(BaseModel):
    themes: list[ChannelThemes]
    summary: str


def read(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


class PredictReadThemes(Block[ReadThemesInput, ReadThemesOutput]):
    name = "predict_read_themes"
    input_model = ReadThemesInput
    output_model = ReadThemesOutput

    def run(
        self, inputs: ReadThemesInput, ctx: BlockContext
    ) -> BlockResult[ReadThemesOutput]:
        out = ROOT / inputs.source / "output"
        described = {
            r["theme"]: r["description"]
            for r in read(stage_path(out, "theme_filter_stage2.csv"))
        }
        words = {
            r["theme"]: r["story_words"] for r in read(TREND / "theme_mapping.csv")
        }
        result = []
        for cid in inputs.channels:
            pool = read(stage_path(out, f"{cid}_schedule_pool_stage6.csv"))
            hours: dict[str, float] = defaultdict(float)
            for r in pool:
                hours[r["theme"]] += float(r["on_air_minutes"]) / 60
            planned = {r["theme"] for r in pool if r["in_plan"] == "yes"}
            result.append(
                ChannelThemes(
                    channel_id=cid,
                    themes=[
                        Held(
                            theme=t,
                            description=described.get(t, ""),
                            story_words=words.get(t, ""),
                            hours=h,
                            planned=t in planned,
                        )
                        for t, h in hours.items()
                    ],
                )
            )
        summary = "; ".join(
            f"{c.channel_id} holds {len(c.themes)} themes" for c in result
        )
        ctx.note(summary)
        return ctx.result(ReadThemesOutput(themes=result, summary=summary))
