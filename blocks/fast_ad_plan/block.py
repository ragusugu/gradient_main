"""fast_ad_plan: Stage 7: how many spots of each break carry ads (gold, silver, bronze) and how many carry promos."""

from __future__ import annotations

from contract.block import Block, BlockContext, BlockResult
from fastlib.runtime import FastIn, FastOut, FastPromptIn, run_stage, settings_for  # noqa: F401

GROUPS = {"scope", "dayparts", "tiers", "ads"}
RUN = ("use_agent", "keep_saved")
Settings = settings_for(GROUPS, RUN)


class FastAdPlan(Block[FastPromptIn, FastOut]):
    name = "fast_ad_plan"
    input_model = FastPromptIn
    output_model = FastOut
    settings_model = Settings

    def run(self, inputs: FastPromptIn, ctx: BlockContext) -> BlockResult[FastOut]:
        return run_stage("ads", inputs, ctx, Settings.model_validate(ctx.settings))
