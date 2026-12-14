"""trends_load_searches: the Google Trends interest of each topic in each region.

Reads the table the collection saved (trend_interest.csv) for the chosen regions and hands the rows on in memory. A live run of the collection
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
        default=True,
        description="Use Google searches. Off: this source adds no records.",
    )


class LoadSearchesInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_dir: str
    regions: list[str]


class LoadSearchesOutput(BaseModel):
    interest: list[dict[str, str]]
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


class TrendsLoadSearches(Block[LoadSearchesInput, LoadSearchesOutput]):
    name = "trends_load_searches"
    input_model = LoadSearchesInput
    output_model = LoadSearchesOutput
    settings_model = Settings

    def run(
        self, inputs: LoadSearchesInput, ctx: BlockContext
    ) -> BlockResult[LoadSearchesOutput]:
        s = Settings.model_validate(ctx.settings)
        folder = checked(inputs.source_dir, inputs.regions)
        if not s.enabled:
            ctx.note("switched off: no records from this source")
            return ctx.result(LoadSearchesOutput(interest=[], summary="switched off"))
        regions = inputs.regions
        interest = [
            r for r in read(folder, "trend_interest.csv") if r.get("geo") in regions
        ]
        summary = f"{len(interest)} Google interest readings"
        ctx.note(summary)
        return ctx.result(LoadSearchesOutput(interest=interest, summary=summary))
