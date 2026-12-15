"""time_slots (stage 4): airings are split over the slots by minutes, and each channel gets a ranking for movies and episodes."""

import json
from pathlib import Path

from blocks.fast_time_slots.time_slots import analyse, main, span, split_by_slot  # noqa: E402

SLOTS = [{"name": "night", "from": 0, "to": 12}, {"name": "day", "from": 12, "to": 24}]


def _row(
    kind: str, day: str, start: str, end: str, hours: float, title: str = "T"
) -> dict[str, str]:
    return {
        "channel_id": "C",
        "kind": kind,
        "date": day,
        "start": start,
        "end": end,
        "viewing_hours": str(hours),
        "title": title,
        "genre": "drama",
    }


def test_an_airing_is_split_over_the_slots_by_minutes_also_across_midnight() -> None:
    start, end = span(_row("film", "2026-12-01", "11:30", "12:30", 0))
    assert split_by_slot(start, end, SLOTS) == {"night": 30.0, "day": 30.0}
    start, end = span(
        _row("film", "2026-12-01", "23:00", "01:00", 0)
    )  # ends after midnight
    assert split_by_slot(start, end, SLOTS) == {"day": 60.0, "night": 60.0}


def test_hours_follow_the_minutes_and_the_best_slot_is_found_per_kind_and_day_type() -> (
    None
):
    history = [
        _row(
            "film", "2026-12-01", "11:30", "12:30", 100.0, "A"
        ),  # a Tuesday: 50 h night, 50 h day
        _row("film", "2026-12-01", "13:00", "14:00", 40.0, "B"),  # day
        _row("episode", "2026-12-05", "02:00", "03:00", 30.0, "E"),  # a Saturday, night
    ]
    result = analyse(history, SLOTS)
    movies = result["movies"]["all"]
    assert movies["best_slot"] == "day" and movies["total_hours"] == 140.0
    assert [(r["slot"], r["hours"]) for r in movies["ranking"]] == [
        ("day", 90.0),
        ("night", 50.0),
    ]
    assert (
        movies["ranking"][0]["top_title"] == "A"
        and movies["ranking"][0]["share_percent"] == 64.3
    )
    assert (
        result["movies"]["weekend"]["best_slot"] is None
        and result["episodes"]["weekend"]["best_slot"] == "night"
    )
    assert result["episodes"]["weekday"]["ranking"] == []


def test_the_json_is_written_for_a_channel_and_a_channel_with_only_films_has_no_best_episode_slot(
    tmp_path: Path,
) -> None:
    src = Path(__file__).resolve().parent.parent / "data/out/in"
    docs = main(["FC15"], src, tmp_path)
    saved = json.loads(
        (tmp_path / "stage4_slots/FC15_time_slots_stage4.json").read_text()
    )
    assert (
        saved == docs["FC15"]
        and saved["episodes"]["all"]["best_slot"] is None
        and saved["movies"]["all"]["best_slot"]
    )
    assert (
        abs(sum(r["share_percent"] for r in saved["movies"]["all"]["ranking"]) - 100)
        < 0.5
    )  # the shares add up to the whole
