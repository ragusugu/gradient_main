from __future__ import annotations

import csv
from datetime import date

import pytest

from contract.block import make_context
from usecase.run import ROOT

from .block import (
    BuildInput,
    PredictBuildEvents,
    actor_events,
    festival_events,
    next_day,
)

FESTIVALS = [
    {
        "name": "Pongal",
        "kind": "festival",
        "language": "ta",
        "state": "IN-TN",
        "month_day": "01-14",
        "date": "",
        "days": "4",
        "note": "harvest",
    },
    {
        "name": "Onam",
        "kind": "festival",
        "language": "ml",
        "state": "IN-KL",
        "month_day": "",
        "date": "2027-08-25",
        "days": "12",
        "note": "harvest",
    },
]


def test_a_fixed_day_comes_round_in_the_next_year_and_a_dated_one_only_when_it_is_in_the_window() -> (
    None
):
    assert next_day("01-14", date(2026, 12, 13)) == date(2027, 1, 14)
    found = festival_events(FESTIVALS, date(2026, 12, 13), date(2027, 6, 1))
    assert [(e["name"], e["end_date"]) for e in found] == [
        ("Pongal", date(2027, 1, 17))
    ]  # Onam is after the window


def test_actor_days_are_the_same_for_the_same_seed_and_name_a_birthday_or_a_death_anniversary() -> (
    None
):
    titles = [
        {"language": "ta", "production_state": "IN-TN", "cast": "A B|C D"}
    ] * 3 + [{"language": "te", "production_state": "IN-AP", "cast": "X Y"}]
    one = actor_events(titles, date(2026, 12, 13), date(2027, 12, 13), 5, 42)
    assert one == actor_events(titles, date(2026, 12, 13), date(2027, 12, 13), 5, 42)
    assert {e["name"].split(" ")[0] for e in one} <= {
        "A",
        "C",
    }  # only the Tamil Nadu cast
    assert all(e["name"].endswith(("birthday", "death anniversary")) for e in one)


def test_it_writes_events_csv_without_a_source_column_and_with_no_past_event() -> None:
    out = PredictBuildEvents().run(BuildInput(), make_context(settings={})).output
    rows = list(csv.DictReader((ROOT / out.path).open()))
    assert out.path == "data/out/predict/events.csv" and len(rows) == out.rows > 0
    assert list(rows[0]) == [
        "event_id",
        "date",
        "end_date",
        "name",
        "kind",
        "language",
        "state",
        "suggested_note",
    ]
    assert min(r["date"] for r in rows) >= "2026-12-13" and [
        r["event_id"] for r in rows
    ][:2] == ["E001", "E002"]


def test_a_folder_outside_data_out_is_refused() -> None:
    with pytest.raises(ValueError):
        PredictBuildEvents().run(
            BuildInput(), make_context(settings={"data_dir": "runs"})
        )
