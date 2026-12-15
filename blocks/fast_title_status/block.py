"""fast_title_status: The ladder: a title that performs poorly is paused, tried again, and retired if still poor."""

from __future__ import annotations

from contract.block import Block, BlockContext, BlockResult

from . import title_status
from .settings import DEFAULTS, VARIABLES, Settings
from .workspace import ROOT, FastIn, FastOut, FastPromptIn, open_workspace, pick  # noqa: F401


def stage(src, out, channels, s, model, prompts):
    notes = []
    for c in channels:
        rows = title_status.main(c, src, out)
        notes.append(f"{c} {sum(r['status'] != 'active' for r in rows)} not active")
    return "; ".join(notes), [f"{c}_title_status_stage6.csv" for c in channels]


class FastTitleStatus(Block[FastIn, FastOut]):
    name = "fast_title_status"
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
