"""data/channels_gen.py: the figures of a channel on air follow from the dataset's own viewing and ad files."""

import csv
import json
from pathlib import Path

import pytest

from data import channels_gen


def _write(path: Path, rows: list[dict[str, object]]) -> None:
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def test_profit_is_revenue_minus_streaming_and_most_viewed_is_the_top_title(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "meta.json").write_text(json.dumps({"as_of_date": "2026-12-06"}))
    titles = [
        {
            "title_id": f"T{i}",
            "kind": "film",
            "series_id": "",
            "title": f"Film {i}",
            "language": "ta",
            "production_state": "IN-TN",
            "genre": "drama",
            "release_year": 2000 + i,
            "synopsis": "a police inspector story",
            "cast": "A B",
        }
        for i in range(5)
    ]
    _write(tmp_path / "titles_regional.csv", titles)
    _write(
        tmp_path / "costs.csv",
        [
            {"key": "impressions_per_viewing_hour", "value": 10},
            {"key": "stream_cost_per_channel_day", "value": 100},
        ],
    )
    _write(
        tmp_path / "ad_demand_weekly.csv",
        [
            {
                "genre": "drama",
                "territory": "IN",
                "week": "2026-11-30",
                "fill_rate": 0.5,
                "cpm": 200,
            }
        ],
    )
    # the last full month is November; December is the current month and is ignored
    _write(
        tmp_path / "viewing_monthly.csv",
        [
            {"title_id": f"T{i}", "month": m, "viewing_hours": 1000 * (i + 1) * k}
            for i in range(5)
            for m, k in (("2026-11", 1), ("2026-12", 9))
        ],
    )
    _write(
        tmp_path / "trend_themes.csv",
        [
            {
                "rank": "1",
                "theme": "police",
                "description": "Police stories",
                "archive_genres": "drama",
                "story_words": "police; inspector",
                "actors": "",
            }
        ],
    )
    _write(
        tmp_path / "topics.csv",
        [
            {"topic": "Topic A", "genre": "drama"},
            {"topic": "Topic B", "genre": "action"},
        ],
    )
    _write(
        tmp_path / "top_trends.csv",
        [
            {"topic": "Topic A", "language": "ta", "trend_score": "60.0"},
            {"topic": "Topic B", "language": "ta", "trend_score": "90.0"},
        ],
    )
    monkeypatch.setattr(channels_gen, "CHANNELS", channels_gen.CHANNELS[:1])
    channels_gen.main(tmp_path, 1)
    row = next(csv.DictReader((tmp_path / "channels.csv").open()))
    assert (
        row["month"] == "2026-11"
        and row["most_viewed"] == "Film 4"
        and float(row["most_viewed_hours"]) == 5000
    )
    assert (
        row["latest_movie"] == "Film 4"
        and row["latest_movie_year"] == "2004"
        and float(row["latest_movie_hours"]) == 5000
    )
    assert row["most_viewed_theme"] == "police"  # genre drama +2, two story words +2
    assert (
        row["trending_topics"] == "Topic A (60.0)"
    )  # Topic B is an action topic, not the channel's genre
    hours = 1000 * (1 + 2 + 3 + 4 + 5)
    revenue = hours * 10 * 0.5 * 200 / 1000
    assert float(row["revenue_usd"]) == revenue and float(row["cost_usd"]) == 30 * 100
    assert float(row["last_profit_usd"]) == revenue - 3000
    assert row["language_name"] == "Tamil" and row["state"] == "IN-TN"
    assert {
        r["title_id"] for r in csv.DictReader((tmp_path / "channel_titles.csv").open())
    } == {t["title_id"] for t in titles}


def test_there_are_twenty_channels_five_for_each_of_four_languages_with_a_state() -> (
    None
):
    assert (
        len(channels_gen.CHANNELS) == 20
        and len({c[0] for c in channels_gen.CHANNELS}) == 20
    )
    for code in channels_gen.LANGUAGES:
        mine = [c for c in channels_gen.CHANNELS if c[3] == code]
        assert len(mine) == 5 and all(
            c[4] in channels_gen.BRANDS[code][2] for c in mine
        )
