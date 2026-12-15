"""fast_rights_split: Stage 5: splits the matched titles by channel and checks their rights with the contract tool."""

from __future__ import annotations

from contract.block import Block, BlockContext, BlockResult

from . import rights_split
from .settings import DEFAULTS, VARIABLES, Settings
from .workspace import ROOT, FastIn, FastOut, FastPromptIn, open_workspace, pick  # noqa: F401


def stage(src, out, channels, s, model, prompts):
    done = rights_split.main(channels, src, out)
    return ", ".join(
        f"{c} {sum(r['status'] == 'cleared' for r in rows)} usable"
        for c, rows in done.items()
    ), [f"{c}_theme_movies_stage5.csv" for c in channels]


class FastRightsSplit(Block[FastIn, FastOut]):
    name = "fast_rights_split"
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
