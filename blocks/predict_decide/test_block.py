from __future__ import annotations

from contract.block import make_context

from .block import DecideInput, PredictDecide

EVENTS = [
    {
        "event_id": "E1",
        "date": "2027-01-14",
        "name": "Pongal",
        "kind": "festival",
        "language": "ta",
        "state": "IN-TN",
        "suggested_note": "",
    },
    {
        "event_id": "E2",
        "date": "2027-02-20",
        "name": "Awards",
        "kind": "ceremony",
        "language": "all",
        "state": "all",
        "suggested_note": "",
    },
    {
        "event_id": "E3",
        "date": "2027-03-01",
        "name": "Nothing",
        "kind": "x",
        "language": "all",
        "state": "all",
        "suggested_note": "",
    },
]
THEMES = [
    {
        "theme": "family",
        "description": "",
        "story_words": "",
        "hours": 58.0,
        "planned": False,
    },
    {
        "theme": "death",
        "description": "",
        "story_words": "",
        "hours": 90.0,
        "planned": True,
    },
]


def test_the_agent_is_used_where_it_answered_then_the_rules_then_none() -> None:
    inputs = DecideInput(
        first_day="2026-12-13",
        events=[{"channel_id": "FC01", "events": EVENTS}],
        themes=[{"channel_id": "FC01", "themes": THEMES}],
        rule_picks=[
            {
                "channel_id": "FC01",
                "picks": [
                    {"event_id": "E1", "themes": ["family"], "why": "words"},
                    {"event_id": "E2", "themes": ["death"], "why": "words"},
                ],
            }
        ],
        agent_picks=[
            {
                "channel_id": "FC01",
                "picks": [{"event_id": "E1", "themes": ["death"], "why": "agent says"}],
            }
        ],
    )
    rows = PredictDecide().run(inputs, make_context()).output.rows[0].rows
    assert [(r.event_id, r.theme, r.source) for r in rows] == [
        ("E1", "death", "agent"),
        ("E2", "death", "rule"),
        ("E3", "", "none"),
    ]
    assert (
        rows[0].in_plan == "yes"
        and rows[0].hours_held == "90.0"
        and rows[0].launch_week == "5"
        and rows[2].in_plan == ""
    )
