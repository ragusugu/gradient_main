from __future__ import annotations

import csv
import shutil

import pytest

from contract.block import make_context
from scout.themes import Record
from usecase.run import ROOT

from .block import TrendsWrite, WriteInput


def test_trends_csv_has_the_known_columns_and_only_records_with_a_theme() -> None:
    folder = "data/out/_test_write"
    records = [
        Record(
            record="N-1",
            region="IN-TN",
            source="news",
            title="Vettuvam",
            text="x",
            themes=["police"],
            names=["Ravi"],
            check="verified",
        ),
        Record(record="N-2", region="IN-TN", source="news", title="none", text="x"),
    ]
    try:
        out = (
            TrendsWrite()
            .run(
                WriteInput(records=records),
                make_context(settings={"output_dir": folder}),
            )
            .output
        )
        rows = list(csv.DictReader((ROOT / folder / "trends.csv").open()))
        assert (
            out.rows == 1
            and rows[0]["record"] == "N-1"
            and rows[0]["theme"] == "police"
            and rows[0]["origin"] == "real"
        )
        assert list(rows[0]) == [
            "record",
            "region",
            "source",
            "theme",
            "title",
            "movie",
            "names",
            "views",
            "interest",
            "searches",
            "date",
            "check",
            "origin",
        ]
    finally:
        shutil.rmtree(ROOT / folder, ignore_errors=True)


def test_a_folder_outside_data_out_or_a_file_name_with_a_path_is_refused() -> None:
    with pytest.raises(ValueError):
        TrendsWrite().run(
            WriteInput(records=[]), make_context(settings={"output_dir": "fast"})
        )
    with pytest.raises(ValueError):
        TrendsWrite().run(
            WriteInput(records=[]), make_context(settings={"file_name": "../x.csv"})
        )
