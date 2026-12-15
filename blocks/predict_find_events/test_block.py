from __future__ import annotations

import shutil

import pytest

from contract.block import make_context
from usecase.run import ROOT

from .block import FindEventsInput, PredictFindEvents, upcoming

CAL = [
    {"event_id": "E1", "date": "2027-01-14", "language": "ta", "state": "IN-TN"},
    {"event_id": "E2", "date": "2027-01-14", "language": "te", "state": "IN-AP"},
    {"event_id": "E3", "date": "2030-01-01", "language": "all", "state": "all"},
]


def test_only_the_events_of_the_channels_language_and_state_inside_the_window_are_kept() -> (
    None
):
    from datetime import date

    got = upcoming(CAL, {"language": "ta", "state": "IN-TN"}, date(2026, 12, 13), 6)
    assert [e["event_id"] for e in got] == ["E1"]


def test_a_run_makes_its_own_folder_and_leaves_the_source_alone() -> None:
    run = "runs/predict/_test_find"
    try:
        out = (
            PredictFindEvents()
            .run(
                FindEventsInput(),
                make_context(settings={"run_dir": run, "event_lookahead_weeks": 20}),
            )
            .output
        )
        assert (
            out.channels == ["FC01", "FC02", "FC03", "FC04", "FC05"]
            and out.source == "data/out"
        )
        assert out.events[0].events and out.first_day == "2026-12-13"
        assert (
            '"event_lookahead_weeks": 20'
            in (ROOT / run / "in/schedule_settings.json").read_text()
        )
        assert (
            '"event_lookahead_weeks": 12'
            in (ROOT / "data/out/settings/schedule_settings.json").read_text()
        )
    finally:
        shutil.rmtree(ROOT / run, ignore_errors=True)


def test_a_source_that_is_not_a_fast_workspace_is_refused() -> None:
    with pytest.raises((ValueError, FileNotFoundError)):
        PredictFindEvents().run(
            FindEventsInput(), make_context(settings={"source": "fast"})
        )
