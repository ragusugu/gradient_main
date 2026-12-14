"""fast_schedule_week: Stage 6: the agent plans the 7-day schedule day by day; code checks every rule and a rule-based builder takes a day the agent cannot fix."""

from __future__ import annotations

from contract.block import Block, BlockContext, BlockResult
from fastlib.runtime import FastIn, FastOut, FastPromptIn, run_stage, settings_for  # noqa: F401

GROUPS = {"week", "scope", "agent", "dayparts", "breaks", "plan"}
RUN = ("use_agent", "keep_saved")
Settings = settings_for(GROUPS, RUN)


class FastScheduleWeek(Block[FastPromptIn, FastOut]):
    name = "fast_schedule_week"
    input_model = FastPromptIn
    output_model = FastOut
    settings_model = Settings

    def run(self, inputs: FastPromptIn, ctx: BlockContext) -> BlockResult[FastOut]:
        return run_stage("week", inputs, ctx, Settings.model_validate(ctx.settings))
