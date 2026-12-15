"""fast_split_movies: Stage 3: matches the titles to the kept themes by genre, story words and people."""

from __future__ import annotations

from contract.block import Block, BlockContext, BlockResult

from . import split_movies
from .settings import DEFAULTS, VARIABLES, Settings
from .workspace import ROOT, FastIn, FastOut, FastPromptIn, open_workspace, pick  # noqa: F401


def stage(src, out, channels, s, model, prompts):
    rows = split_movies.main(src, out)
    return f"{len(rows)} theme-title rows", ["theme_movies_stage3.csv"]


class FastSplitMovies(Block[FastIn, FastOut]):
    name = "fast_split_movies"
    input_model = FastIn
    output_model = FastOut
    settings_model = Settings

    def run(self, inputs: FastIn, ctx: BlockContext) -> BlockResult[FastOut]:
        s = Settings.model_validate(ctx.settings)
        run = open_workspace(inputs, s, VARIABLES, DEFAULTS)
        src, out = run / "in", run / "output"
        channels = pick(None, src)
        use_agent = bool(getattr(s, "use_agent", False))
        model = ctx.model if use_agent else None
        if use_agent and model is None:
            ctx.note("no model available: the rules decide alone")
        summary, files = stage(
            src, out, channels, s, model, getattr(inputs, "prompts", {})
        )
        ctx.note(summary)
        return ctx.result(
            FastOut(
                workspace=str(run.relative_to(ROOT)),
                channels=channels,
                summary=summary,
                files=sorted(set(files)),
            )
        )
