"""The agent prompts are markdown files in prompts/, filled by prompt_loader."""

from pathlib import Path

import pytest

from blocks.predict_ask_agent.prompt_loader import PROMPTS, load_prompt  # noqa: E402


def test_every_agent_has_its_own_prompt_file() -> None:
    assert {p.stem for p in PROMPTS.glob("*.md")} >= {
        "theme_filter_agent",
        "schedule_day_agent",
        "ad_planner_agent",
    }


def test_placeholders_are_filled_and_a_missing_value_is_an_error() -> None:
    text = load_prompt(
        "theme_filter_agent", categories="natural disaster, finance and markets"
    )
    assert "natural disaster, finance and markets" in text and "{{" not in text
    day = load_prompt("schedule_day_agent", brief="THE BRIEF")
    assert day.endswith("THE BRIEF") and "check_day" in day
    with pytest.raises(KeyError, match="brief"):
        load_prompt("schedule_day_agent")


def test_the_theme_filter_sends_the_prompt_file_to_the_model() -> None:
    import json

    from blocks.fast_filter_themes.theme_filter import filter_themes
    from contract.model import FakeModel

    config = json.loads(
        (
            Path(__file__).resolve().parent.parent
            / "data/out/settings/drop_categories.json"
        ).read_text()
    )
    model = FakeModel(
        [
            json.dumps(
                {
                    "answers": [
                        {"theme": "t", "keep": True, "category": "c", "reason": "r"}
                    ]
                }
            )
        ]
    )
    filter_themes(
        [{"rank": "1", "theme": "t", "description": "d", "people": ""}],
        [],
        config,
        model,
    )
    system = model.seen[0][0].content
    assert (
        system.startswith("# Role")
        and "Drop it when it is about one of these:" in system
        and "natural disaster" in system
    )
