from __future__ import annotations

import json

from contract.block import make_context
from contract.model import FakeModel

from .block import AskAgentInput, PredictAskAgent

EVENT = {
    "event_id": "E1",
    "date": "2027-01-14",
    "name": "Pongal",
    "kind": "festival",
    "language": "ta",
    "state": "IN-TN",
    "suggested_note": "harvest",
}
THEMES = [
    {
        "theme": "family",
        "description": "Family stories",
        "story_words": "",
        "hours": 58.0,
        "planned": False,
    }
]


def ask(answer: dict | None, settings: dict | None = None):
    model = (
        FakeModel([json.dumps({"tool": "final_answer", "args": answer})])
        if answer
        else None
    )
    ctx = make_context(settings=settings or {}, model=model)
    inputs = AskAgentInput(
        events=[{"channel_id": "FC01", "events": [EVENT]}],
        themes=[{"channel_id": "FC01", "themes": THEMES}],
    )
    return PredictAskAgent().run(inputs, ctx).output


def test_a_valid_answer_is_kept() -> None:
    out = ask(
        {
            "events": [
                {"event_id": "E1", "themes": ["family"], "why": "harvest and family"}
            ]
        }
    )
    assert out.agent_picks[0].picks[0].themes == ["family"]


def test_an_invented_theme_an_unknown_event_or_too_many_themes_is_dropped() -> None:
    for bad in (
        {"events": [{"event_id": "E1", "themes": ["invented"], "why": ""}]},
        {"events": [{"event_id": "E9", "themes": ["family"], "why": ""}]},
        {"events": [{"event_id": "E1", "themes": ["family", "family"], "why": ""}]},
    ):
        assert ask(bad, {"predict_max_themes": 1}).agent_picks[0].picks == []


def test_without_a_model_or_with_the_agent_off_nothing_is_asked() -> None:
    assert ask(None).summary == "the agent was not asked"
    assert (
        ask({"events": []}, {"use_agent": False}).summary == "the agent was not asked"
    )


def test_only_unclear_skips_events_the_rules_placed() -> None:
    answer = {"events": [{"event_id": "E1", "themes": ["family"], "why": "x"}]}
    model = FakeModel([json.dumps({"tool": "final_answer", "args": answer})])
    placed = [
        {
            "channel_id": "FC01",
            "picks": [{"event_id": "E1", "themes": ["family"], "why": "rule"}],
        }
    ]
    inputs = AskAgentInput(
        events=[{"channel_id": "FC01", "events": [EVENT]}],
        themes=[{"channel_id": "FC01", "themes": THEMES}],
        rule_picks=placed,
    )
    out = (
        PredictAskAgent()
        .run(inputs, make_context(settings={"only_unclear": True}, model=model))
        .output
    )
    assert out.agent_picks[0].picks == [] and "0 of 1" in out.summary and not model.seen
    unplaced = AskAgentInput(
        events=[{"channel_id": "FC01", "events": [EVENT]}],
        themes=[{"channel_id": "FC01", "themes": THEMES}],
        rule_picks=[
            {
                "channel_id": "FC01",
                "picks": [{"event_id": "E1", "themes": [], "why": "no theme fits"}],
            }
        ],
    )
    model2 = FakeModel([json.dumps({"tool": "final_answer", "args": answer})])
    out2 = (
        PredictAskAgent()
        .run(unplaced, make_context(settings={"only_unclear": True}, model=model2))
        .output
    )
    assert (
        out2.agent_picks[0].picks[0].themes == ["family"] and "1 of 1" in out2.summary
    )
