"""fast_split_movies: Stage 3: matches the titles to the kept themes by genre, story words and people."""

from __future__ import annotations

from contract.block import Block, BlockContext, BlockResult
from fastlib.runtime import FastIn, FastOut, FastPromptIn, run_stage, settings_for  # noqa: F401

GROUPS = {"scope"}
RUN = ()
Settings = settings_for(GROUPS, RUN)


class FastSplitMovies(Block[FastIn, FastOut]):
    name = "fast_split_movies"
    input_model = FastIn
    output_model = FastOut
    settings_model = Settings

    def run(self, inputs: FastIn, ctx: BlockContext) -> BlockResult[FastOut]:
        return run_stage("split", inputs, ctx, Settings.model_validate(ctx.settings))
