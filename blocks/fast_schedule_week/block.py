"""fast_schedule_week: Stage 6: the agent plans the 7-day schedule day by day; code checks every rule and a rule-based builder takes a day the agent cannot fix."""

from __future__ import annotations

from contract.block import Block, BlockContext, BlockResult

from . import schedule_week
from .settings import DEFAULTS, VARIABLES, Settings
from .stages import stage_path
from .workspace import (  # noqa: F401
    ROOT,
    FastIn,
    FastOut,
    FastPromptIn,
    open_workspace,
    pick,
    week_saved,
)


def stage(src, out, channels, s, model, prompts):
    notes, files = [], []
    for c in channels:
        if not (stage_path(out, f"{c}_film_track_record_stage6.csv")).exists():
            notes.append(f"{c} no pool, no week")
        elif week_saved(out, c) and s.keep_saved:
            notes.append(f"{c} saved week kept")
        else:
            doc = schedule_week.main(
                c,
                use_agent=model is not None,
                model=model,
                src=src,
                out=out,
                template=prompts.get("schedule_day_agent"),
                only_unclear=bool(getattr(s, "only_unclear", False)),
            )
            notes.append(
                f"{c} week {'valid' if doc['all_days_ok'] and doc['week_check']['ok'] else 'NOT valid'}, {doc['days_by_agent']} days by agent"
            )
        if week_saved(out, c):
            files += [
                f"{c}_schedule_stage6.csv",
                f"{c}_schedule_breaks_stage6.csv",
                f"{c}_schedule_summary_stage6.json",
            ]
    return "; ".join(notes), files


class FastScheduleWeek(Block[FastPromptIn, FastOut]):
    name = "fast_schedule_week"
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
