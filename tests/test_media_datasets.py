"""Registering a FAST input folder as a snapshot."""

from __future__ import annotations

import importlib
import shutil
from pathlib import Path
from typing import Any

import pytest

datasets: Any = importlib.import_module("demo.media_api.datasets")  # untyped demo code
ROOT: Path = datasets.ROOT
SOURCE = "data/out/in"


def test_a_second_registration_of_the_same_data_uses_the_first_snapshot(
    tmp_path: Path,
) -> None:
    first = datasets.register(SOURCE, tmp_path)
    second = datasets.register(SOURCE, tmp_path)
    assert (
        first["path"] == second["path"]
        and first["fingerprint"] == second["fingerprint"]
    )
    assert (
        first["inventory"]["channels"] == 20
        and first["meta"]["as_of_date"] == "2026-12-06"
    )
    assert (Path(first["path"]) / "calendar/events.csv").is_file()


def test_the_snapshot_holds_every_file_of_the_folder_and_a_change_makes_a_new_one(
    tmp_path: Path,
) -> None:
    snap = Path(datasets.register(SOURCE, tmp_path)["path"])
    assert {f.relative_to(snap) for f in datasets.public_files(snap)} == {
        f.relative_to(ROOT / SOURCE) for f in datasets.public_files(ROOT / SOURCE)
    }
    copy = ROOT / "data" / "_test_dataset"
    try:
        shutil.copytree(ROOT / SOURCE, copy)
        before = datasets.fingerprint(copy)
        (copy / "schedule_settings.json").write_text(
            (copy / "schedule_settings.json").read_text() + " "
        )
        assert datasets.fingerprint(copy) != before
    finally:
        shutil.rmtree(copy, ignore_errors=True)


def test_a_folder_with_a_required_file_missing_or_outside_data_is_refused(
    tmp_path: Path,
) -> None:
    copy = ROOT / "data" / "_test_dataset_missing"
    try:
        shutil.copytree(ROOT / SOURCE, copy)
        (copy / "ad_tiers.json").unlink()
        with pytest.raises(ValueError, match="ad_tiers.json"):
            datasets.register("data/_test_dataset_missing", tmp_path)
    finally:
        shutil.rmtree(copy, ignore_errors=True)
    with pytest.raises(ValueError):
        datasets.register("fast", tmp_path)
