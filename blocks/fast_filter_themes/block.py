"""fast_filter_themes: Stages 1 and 2: the trend themes and the calendar themes (festival, ceremony, national) go through the code filter and then the agent filter."""

from __future__ import annotations

from contract.block import Block, BlockContext, BlockResult
from fastlib.runtime import FastIn, FastOut, FastPromptIn, run_stage, settings_for  # noqa: F401

GROUPS = {"scope", "events"}
RUN = ("dataset_dir", "run_dir", "use_agent", "keep_saved")
Settings = settings_for(GROUPS, RUN)


class FastFilterThemes(Block[FastPromptIn, FastOut]):
    name = "fast_filter_themes"
    input_model = FastPromptIn
    output_model = FastOut
    settings_model = Settings

    def run(self, inputs: FastPromptIn, ctx: BlockContext) -> BlockResult[FastOut]:
        return run_stage("filter", inputs, ctx, Settings.model_validate(ctx.settings))
