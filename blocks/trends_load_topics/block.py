"""trends_load_topics: the topics the collection found (Wikipedia risers and their names).

Reads the table the collection saved (trend_topics.csv) for the chosen regions and hands the rows on in memory. A live run of the collection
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
    source_dir: str = Field(
        default="data/out/live",
        description="The folder of the saved collection (inside data/).",
    )
    regions: list[str] = Field(
        default_factory=lambda: ["IN-TN"],
        description="The regions to read, by code: IN-TN Tamil Nadu, IN-TG Telangana, IN-AP Andhra Pradesh.",
    )


class LoadTopicsInput(BaseModel):
    """No inputs: this block starts the chain."""

    model_config = ConfigDict(extra="forbid")


class LoadTopicsOutput(BaseModel):
    source_dir: str
    regions: list[str]
    topics: list[dict[str, str]]
    summary: str


def read(folder: Path, name: str) -> list[dict[str, str]]:
    path = folder / name
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def checked(s: Settings) -> Path:
    folder = (ROOT / s.source_dir).resolve()
    if (ROOT / "data").resolve() not in folder.parents:
        raise ValueError(f"{s.source_dir} is outside data/")
    unknown = [r for r in s.regions if r not in REGION_NAME]
    if unknown:
        raise ValueError(f"unknown region(s): {', '.join(unknown)}")
    return folder


class TrendsLoadTopics(Block[LoadTopicsInput, LoadTopicsOutput]):
    name = "trends_load_topics"
    input_model = LoadTopicsInput
    output_model = LoadTopicsOutput
    settings_model = Settings

    def run(
        self, inputs: LoadTopicsInput, ctx: BlockContext
    ) -> BlockResult[LoadTopicsOutput]:
        s = Settings.model_validate(ctx.settings)
        folder = checked(s)
        topics = read(folder, "trend_topics.csv")
        summary = f"{len(topics)} topics in {s.source_dir}, for {', '.join(REGION_NAME[r] for r in s.regions)}"
        ctx.note(summary)
        return ctx.result(
            LoadTopicsOutput(
                source_dir=s.source_dir,
                regions=s.regions,
                topics=topics,
                summary=summary,
            )
        )
