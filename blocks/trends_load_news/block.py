"""trends_load_news: the news: articles that explain why a topic trends, with the events they belong to.

Reads the table the collection saved (trend_events.csv and trend_sources.csv) for the chosen regions and hands the rows on in memory. A live run of the collection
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
from scout.themes import REGION_LANG, REGION_NAME  # noqa: E402


class Settings(BaseModel):
    enabled: bool = Field(
        default=True, description="Use news. Off: this source adds no records."
    )


class LoadNewsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_dir: str
    regions: list[str]


class LoadNewsOutput(BaseModel):
    events: list[dict[str, str]]
    sources: list[dict[str, str]]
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


class TrendsLoadNews(Block[LoadNewsInput, LoadNewsOutput]):
    name = "trends_load_news"
    input_model = LoadNewsInput
    output_model = LoadNewsOutput
    settings_model = Settings

    def run(
        self, inputs: LoadNewsInput, ctx: BlockContext
    ) -> BlockResult[LoadNewsOutput]:
        s = Settings.model_validate(ctx.settings)
        folder = checked(inputs.source_dir, inputs.regions)
        regions = inputs.regions
        if not s.enabled:
            ctx.note("switched off: no records from this source")
            return ctx.result(
                LoadNewsOutput(events=[], sources=[], summary="switched off")
            )
        langs = {REGION_LANG.get(r, "") for r in regions}
        events = [
            e
            for e in read(folder, "trend_events.csv")
            if (not langs - {""} or e["language_code"] in langs)
            and any(
                r in e["region_code"].split("|") or e["region_code"] == "IN"
                for r in regions
            )
        ]
        sources = read(folder, "trend_sources.csv")
        summary = f"{len(events)} events and {len(sources)} articles"
        ctx.note(summary)
        return ctx.result(
            LoadNewsOutput(events=events, sources=sources, summary=summary)
        )
