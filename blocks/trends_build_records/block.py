"""trends_build_records: one record for each thing the regions searched, watched or read, from the five collected tables.

A news record is an article that explains a trend, a search record is a Google interest reading, a youtube record is a video with
its views, a trending list record is a line of Google's trending-now list. Nothing is tagged yet.
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from contract.block import Block, BlockContext, BlockResult

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scout.themes import Record, records_from  # noqa: E402


class Settings(BaseModel):
    max_records: int = Field(
        default=1000,
        ge=10,
        le=20000,
        description="The most records kept for one region (the newest ones first).",
    )


class BuildRecordsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    regions: list[str]
    topics: list[dict[str, str]]
    sources: list[dict[str, str]]
    events: list[dict[str, str]]
    interest: list[dict[str, str]]
    videos: list[dict[str, str]]
    snapshots: list[dict[str, str]]


class BuildRecordsOutput(BaseModel):
    regions: list[str]
    records: list[Record]
    summary: str


class TrendsBuildRecords(Block[BuildRecordsInput, BuildRecordsOutput]):
    name = "trends_build_records"
    input_model = BuildRecordsInput
    output_model = BuildRecordsOutput
    settings_model = Settings

    def run(
        self, inputs: BuildRecordsInput, ctx: BlockContext
    ) -> BlockResult[BuildRecordsOutput]:
        s = Settings.model_validate(ctx.settings)
        records: list[Record] = []
        for region in inputs.regions:
            found = records_from(
                region,
                inputs.topics,
                inputs.sources,
                inputs.events,
                inputs.interest,
                inputs.videos,
                inputs.snapshots,
            )
            if len(found) > s.max_records:
                found = sorted(found, key=lambda r: r.date, reverse=True)[
                    : s.max_records
                ]
            records += found
        count = Counter(r.source for r in records)
        summary = f"{len(records)} records: " + ", ".join(
            f"{n} {k}" for k, n in sorted(count.items())
        )
        ctx.note(summary)
        return ctx.result(
            BuildRecordsOutput(regions=inputs.regions, records=records, summary=summary)
        )
