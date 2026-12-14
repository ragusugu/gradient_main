"""fast_time_slots: Stage 4: which part of the day films and episodes are watched most on each channel, from the telecast history."""

from __future__ import annotations

from contract.block import Block, BlockContext, BlockResult
from fastlib.runtime import FastIn, FastOut, FastPromptIn, run_stage, settings_for  # noqa: F401

GROUPS = {"scope", "dayparts"}
RUN = ()
Settings = settings_for(GROUPS, RUN)


class FastTimeSlots(Block[FastIn, FastOut]):
    name = "fast_time_slots"
    input_model = FastIn
    output_model = FastOut
    settings_model = Settings

    def run(self, inputs: FastIn, ctx: BlockContext) -> BlockResult[FastOut]:
        return run_stage("slots", inputs, ctx, Settings.model_validate(ctx.settings))
