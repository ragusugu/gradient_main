"""fast_schedule_pool: The usable titles of each channel with one theme each, the themes planned by the 20% rule, and the film track record."""

from __future__ import annotations

from contract.block import Block, BlockContext, BlockResult

from . import film_tracker, schedule_pool
from .settings import DEFAULTS, VARIABLES, Settings
from .workspace import ROOT, FastIn, FastOut, FastPromptIn, open_workspace, pick  # noqa: F401


def stage(src, out, channels, s, model, prompts):
    notes, files = [], []
    for c in channels:
        _, plan = schedule_pool.main(c, src, out)
        if plan["accepted"]:
            film_tracker.main(c, src, out)
            files += [
                f"{c}_schedule_pool_stage6.csv",
                f"{c}_plan_themes_stage6.json",
                f"{c}_film_track_record_stage6.csv",
            ]
            notes.append(
                f"{c} themes {', '.join(a['theme'] for a in plan['accepted'])}"
            )
        else:
            notes.append(f"{c} no theme reaches the share of the week")
    return "; ".join(notes), files


class FastSchedulePool(Block[FastIn, FastOut]):
    name = "fast_schedule_pool"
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
