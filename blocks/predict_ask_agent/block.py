"""predict_ask_agent: the agent says which of a channel's themes fit each coming event.

For each channel the agent gets the events and the themes the channel holds (with their hours) and answers with up to
`predict_max_themes` themes for each event and a reason. Code checks every answer: the event must exist, every theme must be one
the channel holds, and not more than the allowed number. An answer that fails is dropped here and the next blocks use the rules.
"""

from __future__ import annotations

import json

from pydantic import BaseModel, ConfigDict, Field

from contract.agent import Agent
from contract.block import Block, BlockContext, BlockResult

from .prompt_loader import load_prompt


class Settings(BaseModel):
    predict_max_themes: int = Field(
        default=2,
        ge=1,
        le=3,
        description="The most themes suggested for one event.",
        json_schema_extra={"group": "predict"},
    )
    predict_min_word_length: int = Field(
        default=3,
        ge=2,
        le=8,
        description="The shortest word the keyword match uses between an event and a theme.",
        json_schema_extra={"group": "predict", "unit": "letters"},
    )
    use_agent: bool = Field(
        default=True,
        description="Let the agent decide. Off: the rules decide alone and no model is called.",
        json_schema_extra={"group": "run"},
    )
    only_unclear: bool = Field(
        default=False,
        description="Ask the agent only about events the rules could not place (no theme fits). Off: every event is asked.",
        json_schema_extra={"group": "run"},
    )


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: str
    date: str
    name: str
    kind: str
    language: str
    state: str
    suggested_note: str


class ChannelEvents(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channel_id: str
    events: list[Event]


class Held(BaseModel):
    model_config = ConfigDict(extra="forbid")
    theme: str
    description: str
    story_words: str
    hours: float
    planned: bool


class ChannelThemes(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channel_id: str
    themes: list[Held]


class Pick(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: str
    themes: list[str]
    why: str


class ChannelPicks(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channel_id: str
    picks: list[Pick]


class AskAgentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    events: list[ChannelEvents]
    themes: list[ChannelThemes]
    prompts: dict[str, str] = {}
    rule_picks: list[
        ChannelPicks
    ] = []  # what the rules decided; with only_unclear, events they placed are not asked


class AskAgentOutput(BaseModel):
    agent_picks: list[ChannelPicks]
    summary: str


class EventAnswer(BaseModel):
    event_id: str
    themes: list[str]
    why: str = ""


class Answer(BaseModel):
    events: list[EventAnswer]


class PredictAskAgent(Block[AskAgentInput, AskAgentOutput]):
    name = "predict_ask_agent"
    input_model = AskAgentInput
    output_model = AskAgentOutput
    settings_model = Settings

    def run(
        self, inputs: AskAgentInput, ctx: BlockContext
    ) -> BlockResult[AskAgentOutput]:
        s = Settings.model_validate(ctx.settings)
        if not s.use_agent or ctx.model is None:
            ctx.note(
                "the agent is off or no model is available: the rules decide alone"
            )
            empty = [
                ChannelPicks(channel_id=c.channel_id, picks=[]) for c in inputs.events
            ]
            return ctx.result(
                AskAgentOutput(agent_picks=empty, summary="the agent was not asked")
            )
        prompt = inputs.prompts.get("event_theme_agent") or load_prompt(
            "event_theme_agent"
        )
        held = {c.channel_id: {h.theme: h for h in c.themes} for c in inputs.themes}
        placed = {  # events the rules gave a theme
            (c.channel_id, p.event_id)
            for c in inputs.rule_picks
            for p in c.picks
            if p.themes
        }
        result, accepted, total, every = [], 0, 0, 0
        for ch in inputs.events:
            themes = held.get(ch.channel_id, {})
            every += len(ch.events)
            asked = [
                e
                for e in ch.events
                if not (s.only_unclear and (ch.channel_id, e.event_id) in placed)
            ]
            if not asked or not themes:
                result.append(ChannelPicks(channel_id=ch.channel_id, picks=[]))
                continue
            events = [
                e.model_dump(
                    include={"event_id", "name", "kind", "date", "suggested_note"}
                )
                for e in asked
            ]
            offered = [
                {"theme": t, "description": h.description, "hours": round(h.hours, 1)}
                for t, h in themes.items()
            ]
            agent = Agent(
                ctx.model,
                system=prompt,
                tools=[],
                answer_model=Answer,
                max_steps=3,
                max_tokens=3000,
            )
            run = agent.run(
                f"Events:\n{json.dumps(events)}\nThemes:\n{json.dumps(offered)}"
            )
            ids = {e.event_id for e in asked}
            picks = []
            for a in run.answer.events if run.answer else []:
                if (
                    a.event_id in ids
                    and a.themes
                    and len(a.themes) <= s.predict_max_themes
                    and all(t in themes for t in a.themes)
                ):
                    picks.append(Pick(event_id=a.event_id, themes=a.themes, why=a.why))
            total += len(asked)
            accepted += len(picks)
            result.append(ChannelPicks(channel_id=ch.channel_id, picks=picks))
        summary = (
            f"the agent was asked about {total} of {every} events; "
            f"{accepted} answers were accepted by the checks"
        )
        ctx.note(summary)
        return ctx.result(AskAgentOutput(agent_picks=result, summary=summary))
