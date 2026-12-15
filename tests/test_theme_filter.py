"""theme_filter: stage 1 (code) and stage 2 (agent) drop themes, film evidence keeps them, and removals go to the history."""

import csv
import json
from datetime import datetime
from pathlib import Path

from blocks.fast_filter_themes.theme_filter import (  # noqa: E402
    HISTORY_COLUMNS,
    filter_themes,
    history_rows,
    write_csv,
)
from contract.model import FakeModel  # noqa: E402

CONFIG = json.loads(
    (
        Path(__file__).resolve().parent.parent
        / "data/out/settings/drop_categories.json"
    ).read_text()
)


def _theme(rank: str, name: str, description: str, people: str = "") -> dict[str, str]:
    return {"rank": rank, "theme": name, "description": description, "people": people}


RAIN = _theme("1", "rain", "Heavy rain and waterlogging in cities.", "Murasu:other")
DEATH = _theme(
    "2", "death", "Tributes after the death of a leader.", "B. S. Saroja:actor"
)
GOSSIP = _theme("6", "gossip", "Celebrity gossip of the week.")
SPORT = _theme("3", "cricket", "Cricket matches and tournaments.")
POLITICS = _theme(
    "4",
    "politics",
    "Political leaders and power struggles.",
    "Narendra Modi:politician",
)


def _reply(*answers: tuple[str, bool]) -> str:
    return json.dumps(
        {
            "answers": [
                {"theme": t, "keep": k, "category": "c", "reason": "r"}
                for t, k in answers
            ]
        }
    )


def _by(rows: list[dict[str, str]]) -> dict[str, dict[str, str]]:
    return {r["theme"]: r for r in rows}


def test_stage_1_drops_a_category_but_not_sports_or_politics_and_the_agent_never_sees_a_dropped_theme() -> (
    None
):
    model = FakeModel([_reply(("cricket", True), ("politics", True))])
    rows, _ = filter_themes([RAIN, SPORT, POLITICS], [], CONFIG, model)
    by = _by(rows)
    assert (
        by["rain"]["stage1"] == "drop"
        and by["rain"]["stage1_category"] == "natural disaster"
        and by["rain"]["stage2"] == "not asked"
    )
    assert by["cricket"]["final"] == "keep" and by["politics"]["final"] == "keep"
    assert (
        "rain" not in model.seen[0][1].content
    )  # only the themes that passed stage 1 are sent to the agent


def test_film_evidence_keeps_a_theme_at_stage_1_but_the_agent_decides_alone_at_stage_2() -> (
    None
):
    flood = _theme("1", "flood", "Floods after storms.", "Arya:actor")
    rows, notes = filter_themes(
        [flood, DEATH],
        [],
        CONFIG,
        FakeModel([_reply(("flood", False), ("death", False))]),
    )
    by = _by(rows)
    assert (
        by["flood"]["stage1"] == "pass"
        and "kept by film evidence" in by["flood"]["stage1_reason"]
    )  # the category would drop it
    assert "Arya (actor)" in by["flood"]["film_evidence"]
    assert (
        by["flood"]["final"] == "drop" and by["death"]["final"] == "drop"
    )  # but the agent said drop, and that is final
    assert not notes


def test_the_agent_can_drop_what_no_keyword_caught() -> None:
    rows, _ = filter_themes(
        [GOSSIP], [], CONFIG, FakeModel([_reply(("gossip", False))])
    )
    assert (
        rows[0]["stage1"] == "pass"
        and rows[0]["stage2"] == "drop"
        and rows[0]["final"] == "drop"
    )


def test_without_a_working_agent_stage_1_decides_alone() -> None:
    rows, notes = filter_themes(
        [RAIN, DEATH], [], CONFIG, FakeModel(["not json", "not json"])
    )
    assert [r["final"] for r in rows] == ["drop", "keep"] and rows[1][
        "stage2"
    ] == "skipped"
    assert notes and "stage 1 decides alone" in notes[0]


def test_history_records_how_and_when_each_removal_happened_and_appends(
    tmp_path: Path,
) -> None:
    rows, _ = filter_themes(
        [RAIN, GOSSIP, DEATH],
        [],
        CONFIG,
        FakeModel([_reply(("gossip", False), ("death", True))]),
    )
    when = datetime(2026, 12, 11, 22, 30)
    removed = history_rows(rows, when)
    assert [(r["theme"], r["removed_at_stage"], r["category"]) for r in removed] == [
        ("rain", "1 code", "natural disaster"),
        ("gossip", "2 agent", "c"),
    ]
    assert (
        removed[0]["how_removed"].startswith("matches natural disaster")
        and list(removed[0])[-1] == "date"
        and removed[0]["date"] == "2026-12-11 22:30"
    )
    path = tmp_path / "history.csv"
    write_csv(path, HISTORY_COLUMNS, removed, append=True)
    write_csv(
        path, HISTORY_COLUMNS, removed[:1], append=True
    )  # a second run adds rows, one header
    lines = list(csv.reader(path.open()))
    assert lines[0] == HISTORY_COLUMNS and len(lines) == 4


def test_what_the_agent_says_is_final_even_for_politics_and_sports() -> None:
    leak = _theme(
        "5", "audio leak", "A leaked audio recording.", "Supriya Sule:politician"
    )
    rows, _ = filter_themes(
        [POLITICS, SPORT, leak],
        [],
        CONFIG,
        FakeModel(
            [_reply(("politics", False), ("cricket", True), ("audio leak", False))]
        ),
    )
    assert [r["final"] for r in rows] == ["drop", "keep", "drop"]
    assert rows[0]["stage2"] == "drop" and rows[0]["stage2_reason"] == "r"
