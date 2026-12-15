"""fast_ad_plan: Stage 7: how many spots of each break carry ads (gold, silver, bronze) and how many carry promos."""

from __future__ import annotations

from contract.block import Block, BlockContext, BlockResult

from . import ad_planner
from .settings import DEFAULTS, VARIABLES, Settings
from .stages import stage_path
from .workspace import (  # noqa: F401
    ROOT,
    FastIn,
    FastOut,
    FastPromptIn,
    open_workspace,
    pick,
    week_valid,
)


def stage(src, out, channels, s, model, prompts):
    notes, files = [], []
    for c in channels:
        if not week_valid(out, c):
            notes.append(f"{c} no valid week, no ad plan")
        elif (stage_path(out, f"{c}_ad_plan_stage7.csv")).exists() and s.keep_saved:
            notes.append(f"{c} saved ad plan kept")
            files += [f"{c}_ad_plan_stage7.csv", f"{c}_ad_summary_stage7.json"]
        else:
            doc = ad_planner.main(
                c,
                use_agent=model is not None,
                model=model,
                src=src,
                out=out,
                template=prompts.get("ad_planner_agent"),
            )
            notes.append(f"{c} {doc['ads']} ads, {doc['promos']} promos")
            files += [f"{c}_ad_plan_stage7.csv", f"{c}_ad_summary_stage7.json"]
    return "; ".join(notes), files


class FastAdPlan(Block[FastPromptIn, FastOut]):
    name = "fast_ad_plan"
    input_model = FastPromptIn
    output_model = FastOut
    settings_model = Settings

    def run(self, inputs: FastPromptIn, ctx: BlockContext) -> BlockResult[FastOut]:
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
