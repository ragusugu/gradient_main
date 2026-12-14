"""trends_check_records: an agent tries to disprove each record's themes and names against its own text.

A theme the text does not support, or a name that is not in it, is dropped. Only the records of the themes that can reach the top are
checked. A trailer or a bare title then takes the two themes most records of its own trend carry.
"""

from __future__ import annotations

import sys
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from contract.block import Block, BlockContext, BlockResult

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scout.themes import Record, aggregate, check, inherit  # noqa: E402


class Settings(BaseModel):
    use_agent: bool = Field(
        default=True,
        description="Run the checker agent. Off: the themes are not checked.",
    )
    check_top_themes: int = Field(
        default=15,
        ge=1,
        le=100,
        description="Only the records of this many best themes are checked.",
    )


class CheckRecordsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    regions: list[str]
    records: list[Record]
    prompts: dict[str, str] = {}


class CheckRecordsOutput(BaseModel):
    records: list[Record]
    summary: str


class TrendsCheckRecords(Block[CheckRecordsInput, CheckRecordsOutput]):
    name = "trends_check_records"
    input_model = CheckRecordsInput
    output_model = CheckRecordsOutput
    settings_model = Settings

    def run(
        self, inputs: CheckRecordsInput, ctx: BlockContext
    ) -> BlockResult[CheckRecordsOutput]:
        s = Settings.model_validate(ctx.settings)
        records = inputs.records
        problem = ""
        if s.use_agent and ctx.model is not None:
            for region in inputs.regions:
                mine = [r for r in records if r.region == region]
                keep = {
                    i
                    for row in aggregate(mine, region)[: s.check_top_themes]
                    for i in row["_ids"]
                }
                problem = (
                    check(
                        [r for r in mine if r.record in keep],
                        ctx.model,
                        ctx.note,
                        inputs.prompts.get("trends_check_agent"),
                    )
                    or problem
                )
        else:
            ctx.note(
                "the checker agent is off or no model is available: the themes are not checked"
            )
        inherited = inherit(records)
        states = [r.check for r in records if r.themes]
        summary = (
            f"{states.count('verified')} verified, {states.count('corrected')} corrected, {inherited} took the themes of their trend, "
            f"{sum(1 for r in records if r.themes)} records with a theme"
            + (f"; {problem}" if problem else "")
        )
        ctx.note(summary)
        return ctx.result(CheckRecordsOutput(records=records, summary=summary))
