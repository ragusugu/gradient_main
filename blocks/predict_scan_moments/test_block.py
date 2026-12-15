from __future__ import annotations

import csv
import shutil
from datetime import date
from pathlib import Path

from contract.block import make_context
from contract.model import FakeModel
from usecase.run import ROOT

from .block import PredictScanMoments, ScanInput, _Moment, _Reply, is_known

DATA = "data/out/_test_scan"
HEAD = "event_id,date,end_date,name,kind,language,state,suggested_note\n"


def setup(tmp_name: str = DATA) -> Path:
    d = ROOT / tmp_name
    (d / "in").mkdir(parents=True, exist_ok=True)
    (d / "predict").mkdir(parents=True, exist_ok=True)
    (d / "in/meta.json").write_text('{"as_of_date": "2026-12-14"}', encoding="utf-8")
    (d / "predict/events.csv").write_text(
        HEAD + "E001,2027-01-14,2027-01-17,Pongal,festival,ta,IN-TN,harvest\n",
        encoding="utf-8",
    )
    return d


def test_known_moment_is_spotted() -> None:
    rows = [{"date": "2027-01-14", "name": "Pongal festival"}]
    assert is_known(_Moment(date=date(2027, 1, 15), name="Pongal", kind="news"), rows)
    assert not is_known(
        _Moment(date=date(2027, 3, 1), name="Pongal", kind="news"), rows
    )


def test_model_off_leaves_events_alone() -> None:
    d = setup()
    try:
        ctx = make_context(settings={"data_dir": f"{DATA}"})
        out = PredictScanMoments().run(ScanInput(), ctx).output
        assert out.added == 0 and "off" in out.summary
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_model_adds_new_moments_and_drops_known_and_out_of_window() -> None:
    d = setup()
    reply = _Reply(
        moments=[
            _Moment(date=date(2027, 1, 15), name="Pongal", kind="news"),
            _Moment(
                date=date(2027, 2, 20),
                name="Cricket final",
                kind="sports",
                reason="a big final",
            ),
            _Moment(date=date(2028, 1, 1), name="Far away", kind="news"),
        ]
    )
    try:
        ctx = make_context(
            settings={"data_dir": DATA, "use_model": True},
            model=FakeModel([reply.model_dump_json()]),
        )
        out = PredictScanMoments().run(ScanInput(), ctx).output
        rows = list(csv.DictReader((d / "predict/events.csv").open(encoding="utf-8")))
        assert out.added == 1
        assert [r["name"] for r in rows] == ["Pongal", "Cricket final"] and rows[1][
            "event_id"
        ] == "E002"
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_a_second_run_reuses_the_saved_list_until_refresh() -> None:
    d = setup()
    reply = _Reply(
        moments=[
            _Moment(
                date=date(2027, 2, 20),
                name="Cricket final",
                kind="sports",
                reason="a final",
            )
        ]
    )
    try:
        first = make_context(
            settings={"data_dir": DATA, "use_model": True},
            model=FakeModel([reply.model_dump_json()]),
        )
        PredictScanMoments().run(ScanInput(), first)
        (d / "predict/events.csv").write_text(
            HEAD + "E001,2027-01-14,2027-01-17,Pongal,festival,ta,IN-TN,harvest\n",
            encoding="utf-8",
        )
        again = make_context(
            settings={"data_dir": DATA, "use_model": True}
        )  # no model: the saved list must do
        out = PredictScanMoments().run(ScanInput(), again).output
        assert out.added == 1 and "saved list" in out.summary
        assert (d / "predict/moments_model.csv").is_file()
    finally:
        shutil.rmtree(d, ignore_errors=True)
