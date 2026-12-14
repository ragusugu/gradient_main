"""fast_rights_split: Stage 5: splits the matched titles by channel and checks their rights with the contract tool."""

from __future__ import annotations

from contract.block import Block, BlockContext, BlockResult
from fastlib.runtime import FastIn, FastOut, FastPromptIn, run_stage, settings_for  # noqa: F401

GROUPS = {"scope"}
RUN = ()
Settings = settings_for(GROUPS, RUN)


class FastRightsSplit(Block[FastIn, FastOut]):
    name = "fast_rights_split"
    input_model = FastIn
    output_model = FastOut
    settings_model = Settings

    def run(self, inputs: FastIn, ctx: BlockContext) -> BlockResult[FastOut]:
        return run_stage("rights", inputs, ctx, Settings.model_validate(ctx.settings))
