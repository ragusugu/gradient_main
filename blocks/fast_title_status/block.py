"""fast_title_status: The ladder: a title that performs poorly is paused, tried again, and retired if still poor."""

from __future__ import annotations

from contract.block import Block, BlockContext, BlockResult
from fastlib.runtime import FastIn, FastOut, FastPromptIn, run_stage, settings_for  # noqa: F401

GROUPS = {"ladder", "scope"}
RUN = ()
Settings = settings_for(GROUPS, RUN)


class FastTitleStatus(Block[FastIn, FastOut]):
    name = "fast_title_status"
    input_model = FastIn
    output_model = FastOut
    settings_model = Settings

    def run(self, inputs: FastIn, ctx: BlockContext) -> BlockResult[FastOut]:
        return run_stage("status", inputs, ctx, Settings.model_validate(ctx.settings))
