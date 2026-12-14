"""trends_load_videos: the YouTube videos the regions' topics bring up, with their views.

Reads the table the collection saved (trend_videos.csv) for the chosen regions and hands the rows on in memory. A live run of the collection
(MCP) saves these tables; this block only reads them. Nothing is written.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from contract.block import Block, BlockContext, BlockResult

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scout.themes import REGION_NAME  # noqa: E402


class Settings(BaseModel):
    enabled: bool = Field(
        default=True, description="Use YouTube. Off: this source adds no records."
    )


class LoadVideosInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_dir: str
    regions: list[str]


class LoadVideosOutput(BaseModel):
    videos: list[dict[str, str]]
    summary: str


def read(folder: Path, name: str) -> list[dict[str, str]]:
    path = folder / name
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def checked(source_dir: str, regions: list[str]) -> Path:
    folder = (ROOT / source_dir).resolve()
    if (ROOT / "data").resolve() not in folder.parents:
        raise ValueError(f"{source_dir} is outside data/")
    unknown = [r for r in regions if r not in REGION_NAME]
    if unknown:
        raise ValueError(f"unknown region(s): {', '.join(unknown)}")
    return folder


class TrendsLoadVideos(Block[LoadVideosInput, LoadVideosOutput]):
    name = "trends_load_videos"
    input_model = LoadVideosInput
    output_model = LoadVideosOutput
    settings_model = Settings

    def run(
        self, inputs: LoadVideosInput, ctx: BlockContext
    ) -> BlockResult[LoadVideosOutput]:
        s = Settings.model_validate(ctx.settings)
        folder = checked(inputs.source_dir, inputs.regions)
        if not s.enabled:
            ctx.note("switched off: no records from this source")
            return ctx.result(LoadVideosOutput(videos=[], summary="switched off"))
        regions = inputs.regions
        videos = [
            v for v in read(folder, "trend_videos.csv") if v.get("region") in regions
        ]
        summary = f"{len(videos)} YouTube videos"
        ctx.note(summary)
        return ctx.result(LoadVideosOutput(videos=videos, summary=summary))
