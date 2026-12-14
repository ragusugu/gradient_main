"""fast_schedule_pool: The usable titles of each channel with one theme each, the themes planned by the 20% rule, and the film track record."""

from __future__ import annotations

from contract.block import Block, BlockContext, BlockResult
from fastlib.runtime import FastIn, FastOut, FastPromptIn, run_stage, settings_for  # noqa: F401

GROUPS = {"scope", "events", "breaks", "plan"}
RUN = ()
Settings = settings_for(GROUPS, RUN)


class FastSchedulePool(Block[FastIn, FastOut]):
    name = "fast_schedule_pool"
    input_model = FastIn
    output_model = FastOut
    settings_model = Settings

    def run(self, inputs: FastIn, ctx: BlockContext) -> BlockResult[FastOut]:
        return run_stage("pool", inputs, ctx, Settings.model_validate(ctx.settings))
