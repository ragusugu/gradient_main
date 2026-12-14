from __future__ import annotations

import csv
import shutil

import pytest

from contract.block import make_context
from usecase.run import ROOT

from .block import PredictWrite, WriteInput

ROW = {
    "event_id": "E1",
    "event": "Pongal",
    "kind": "festival",
    "date": "2027-01-14",
    "days_ahead": "32",
    "launch_week": "5",
    "theme": "family",
    "in_plan": "no",
    "hours_held": "58.0",
    "source": "rule",
    "why": "w",
}


def test_one_csv_for_each_channel_is_written_into_the_run_folder() -> None:
    run = "runs/predict/_test_write"
    try:
        out = (
            PredictWrite()
            .run(
                WriteInput(workspace=run, rows=[{"channel_id": "FC01", "rows": [ROW]}]),
                make_context(),
            )
            .output
        )
        rows = list(
            csv.DictReader(
                (ROOT / run / "predict/FC01_event_themes_predict.csv").open()
            )
        )
        assert rows[0]["theme"] == "family" and out.files == [
            "predict/FC01_event_themes_predict.csv"
        ]
    finally:
        shutil.rmtree(ROOT / run, ignore_errors=True)


def test_a_folder_outside_runs_is_refused() -> None:
    with pytest.raises(ValueError):
        PredictWrite().run(WriteInput(workspace="data/out", rows=[]), make_context())
