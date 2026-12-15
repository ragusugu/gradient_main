"""fast_filter_themes: Stages 1 and 2: the trend themes and the calendar themes (festival, ceremony, national) go through the code filter and then the agent filter."""

from __future__ import annotations

from contract.block import Block, BlockContext, BlockResult

from . import theme_filter
from .settings import DEFAULTS, VARIABLES, Settings
from .stages import stage_path
from .workspace import ROOT, FastIn, FastOut, FastPromptIn, open_workspace, pick  # noqa: F401


def stage(src, out, channels, s, model, prompts):
    rules_only = model is None
    saved = (stage_path(out, "theme_filter_stage2.csv")).exists() and s.keep_saved
    theme_filter.run(
        rules_only,
        only_new=saved,
        src=src,
        out=out,
        model=model,
        template=prompts.get("theme_filter_agent"),
    )
    if saved:
        theme_filter.sync_mapping(src, out)
    rows = list(
        __import__("csv").DictReader(
            (stage_path(out, "theme_filter_stage2.csv")).open()
        )
    )
    kept = [r["theme"] for r in rows if r["final"] == "keep"]
    return (
        f"{len(kept)} themes kept ({'agent' if model else 'rules only'}{', saved result kept' if saved else ''})",
        ["theme_filter_stage1.csv", "theme_filter_stage2.csv", "history.csv"],
    )


class FastFilterThemes(Block[FastPromptIn, FastOut]):
    name = "fast_filter_themes"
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
