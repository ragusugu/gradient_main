from __future__ import annotations

import csv
import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from contract.block import make_context
from usecase.run import ROOT

from .block import BuildThemesInput, TrendsBuildThemes, person_types

FOLDER = "data/out/_test_trend"


def record(
    i: str, theme: str, source: str, views: int, topic: str = "T1"
) -> dict[str, Any]:
    return {
        "record": i,
        "region": "IN-TN",
        "source": source,
        "title": theme,
        "text": theme,
        "views": views,
        "topic_id": topic,
        "themes": [theme],
        "names": ["Ana Bee"],
    }


@pytest.fixture
def folder() -> Iterator[Path]:
    path = ROOT / FOLDER
    path.mkdir(parents=True, exist_ok=True)
    (path / "theme_mapping.csv").write_text(
        "theme,archive_genres,story_words\npiracy,crime; action,stolen\n",
        encoding="utf-8",
    )
    yield path
    shutil.rmtree(path, ignore_errors=True)


def run(folder: Path, **settings: object) -> Any:
    inputs = BuildThemesInput(
        regions=["IN-TN"],
        records=[
            record("r1", "piracy", "news", 100),
            record("r2", "piracy", "youtube", 900),
            record("r3", "unknown theme", "news", 50),
        ],
        topics=[
            {
                "category": "person",
                "canonical_name": "Ana Bee",
                "topic_name": "அனா",
                "person_type": "actor",
                "aliases": '["A. Bee"]',
            }
        ],
        events=[
            {"topic_id": "T1", "event_kind": "release", "event_start": "2026-12-01"}
        ],
    )
    return (
        TrendsBuildThemes()
        .run(
            inputs,
            make_context(
                settings={
                    "output_dir": FOLDER,
                    "mapping_file": f"{FOLDER}/theme_mapping.csv",
                    "use_agent": False,
                    **settings,
                }
            ),
        )
        .output
    )


def test_only_themes_of_the_mapping_are_written_with_people_sources_and_events(
    folder: Path,
) -> None:
    out = run(folder)
    rows = list(csv.DictReader((folder / "trend_themes.csv").open()))
    assert out.unmapped == ["unknown theme"] and [r["theme"] for r in rows] == [
        "piracy"
    ]
    assert list(rows[0]) == [
        "rank",
        "region",
        "theme",
        "description",
        "score",
        "people",
        "origin",
        "event_kinds",
        "latest_event_date",
        "source",
    ]
    assert (
        rows[0]["people"] == "Ana Bee:actor"
        and rows[0]["origin"] == "news; youtube"
        and rows[0]["event_kinds"] == "release"
    )
    assert rows[0]["latest_event_date"] == "2026-12-01" and rows[0]["rank"] == "1"


def test_a_saved_description_is_kept_when_the_agent_is_off(folder: Path) -> None:
    (folder / "trend_themes.csv").write_text(
        "rank,region,theme,description\n1,IN-TN,piracy,Film piracy and leaks.\n",
        encoding="utf-8",
    )
    run(folder)
    assert (
        list(csv.DictReader((folder / "trend_themes.csv").open()))[0]["description"]
        == "Film piracy and leaks."
    )


def test_a_folder_outside_data_out_and_a_missing_mapping_are_refused(
    folder: Path,
) -> None:
    with pytest.raises(ValueError):
        run(folder, output_dir="runs")
    (folder / "theme_mapping.csv").unlink()
    with pytest.raises(FileNotFoundError):
        run(folder)


def test_a_person_is_found_by_name_or_alias() -> None:
    types = person_types(
        [
            {
                "category": "person",
                "canonical_name": "A B",
                "topic_name": "ஏ",
                "person_type": "",
                "aliases": '["Abe"]',
            }
        ]
    )
    assert types["Abe"] == "other" and types["A B"] == "other"


def test_evergreen_themes_follow_the_real_ones_with_their_own_description_and_the_trends_source(
    folder: Path,
) -> None:
    (folder / "theme_mapping.csv").write_text(
        "theme,archive_genres,story_words,description,evergreen\npiracy,crime,stolen,,\nprank,comedy,prank; silly,Silly pranks that get out of hand,yes\n",
        encoding="utf-8",
    )
    run(folder)
    rows = list(csv.DictReader((folder / "trend_themes.csv").open()))
    assert [r["theme"] for r in rows] == ["piracy", "prank"]
    assert (
        rows[1]["origin"] == "archive"
        and rows[1]["source"] == "trends"
        and rows[1]["description"].startswith("Silly")
    )
    assert float(rows[1]["score"]) < float(rows[0]["score"])
    run(folder, evergreen=False)
    assert [
        r["theme"] for r in csv.DictReader((folder / "trend_themes.csv").open())
    ] == ["piracy"]
