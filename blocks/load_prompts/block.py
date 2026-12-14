"""load_prompts: connects the agent prompts (prompts/*.md) to a pipeline.

A pipeline starts with this block. It reads the prompt files it is asked for and hands their texts to the blocks that ask an agent, so the
instructions an agent gets are one visible step of the run: chosen by name, and changeable for one run without touching the file
(`overrides`). A prompt may hold {{placeholders}} (the theme filter's drop categories, the day planner's brief); the agent block that
owns the prompt fills them in.
"""

from __future__ import annotations

import re
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from contract.block import Block, BlockContext, BlockResult

PROMPTS = Path(__file__).resolve().parents[2] / "prompts"
NAME = re.compile(r"^[a-z][a-z0-9_]{0,60}$")
EVERY = [
    "theme_filter_agent",
    "schedule_day_agent",
    "ad_planner_agent",
    "event_theme_agent",
    "trends_tag_agent",
    "trends_check_agent",
]


class Settings(BaseModel):
    names: list[str] = Field(
        default_factory=lambda: list(EVERY),
        description="The prompt files to load, by name (prompts/<name>.md).",
    )
    overrides: dict[str, str] = Field(
        default_factory=dict,
        description="A prompt name and the text to use for it in this run, instead of its file. The file is not changed.",
    )


class LoadPromptsInput(BaseModel):
    """No inputs: this block starts the chain."""

    model_config = ConfigDict(extra="forbid")


class LoadPromptsOutput(BaseModel):
    prompts: dict[str, str]
    placeholders: dict[str, list[str]]
    summary: str


class LoadPrompts(Block[LoadPromptsInput, LoadPromptsOutput]):
    name = "load_prompts"
    input_model = LoadPromptsInput
    output_model = LoadPromptsOutput
    settings_model = Settings

    def run(
        self, inputs: LoadPromptsInput, ctx: BlockContext
    ) -> BlockResult[LoadPromptsOutput]:
        s = Settings.model_validate(ctx.settings)
        bad = [n for n in [*s.names, *s.overrides] if not NAME.match(n)]
        if bad:
            raise ValueError(f"not a prompt name: {', '.join(bad)}")
        unknown = [n for n in s.overrides if n not in s.names]
        if unknown:
            raise ValueError(
                f"an override for a prompt that is not loaded: {', '.join(unknown)}"
            )
        prompts: dict[str, str] = {}
        for name in s.names:
            if name in s.overrides:
                prompts[name] = s.overrides[name].strip()
                ctx.decide(
                    name,
                    "overridden",
                    "this run uses the text in the settings, not the file",
                )
                continue
            path = PROMPTS / f"{name}.md"
            if not path.is_file():
                raise FileNotFoundError(f"prompts/{name}.md does not exist")
            prompts[name] = path.read_text(encoding="utf-8").strip()
        placeholders = {
            n: sorted(set(re.findall(r"\{\{(\w+)\}\}", t))) for n, t in prompts.items()
        }
        summary = f"{len(prompts)} prompts loaded" + (
            f", {len(s.overrides)} overridden" if s.overrides else ""
        )
        ctx.note(summary)
        return ctx.result(
            LoadPromptsOutput(
                prompts=prompts, placeholders=placeholders, summary=summary
            )
        )
