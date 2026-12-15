"""The model is never needed: a step that makes too many calls, or a model that fails, leaves the rules to decide."""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from typing import Any

import pytest

from contract.model import BudgetExceeded, FakeModel
from usecase.model_adapters import cap_calls
from usecase.run import ROOT, run_usecase

DATA_IN = ROOT / "data/out/in"
EVENTS = ROOT / "data/out/predict/events.csv"
TREND = ROOT / "data/out/trend"
FAST_RUN, PREDICT_RUN, TRENDS_OUT = (
    "runs/fast/_test_cap",
    "runs/predict/_test_cap",
    "data/out/_test_cap_trends",
)


def test_a_step_stops_at_its_call_cap_and_the_next_step_starts_fresh() -> None:
    model = FakeModel(["a", "b", "c", "d"])
    cap_calls(model)
    model.budget.begin_step(2)  # type: ignore[attr-defined]
    model.complete([{"role": "user", "content": "1"}])
    model.complete([{"role": "user", "content": "2"}])
    with pytest.raises(BudgetExceeded, match="call cap"):
        model.complete([{"role": "user", "content": "3"}])
    model.budget.begin_step(2)  # type: ignore[attr-defined]
    model.complete([{"role": "user", "content": "4"}])


@pytest.fixture
def keep_data() -> Iterator[None]:
    saved = EVENTS.read_text(encoding="utf-8")
    trend = {p.name: p.read_bytes() for p in TREND.iterdir()}
    yield
    EVENTS.write_text(saved, encoding="utf-8")
    for name, body in trend.items():
        (TREND / name).write_bytes(body)
    for run in (FAST_RUN, PREDICT_RUN, TRENDS_OUT):
        shutil.rmtree(ROOT / run, ignore_errors=True)


@pytest.mark.parametrize(
    ("usecase", "overrides"),
    [
        (
            "usecase.yaml",
            {
                "filter": {"run_dir": FAST_RUN, "use_agent": True},
                "week": {"use_agent": True},
                "ads": {"use_agent": True},
            },
        ),
        (
            "predict.yaml",
            {
                "events": {"run_dir": PREDICT_RUN, "source": "runs/fast/run"},
                "scan": {"use_model": True, "refresh": True},
                "agent": {"use_agent": True},
            },
        ),
        (
            "trends.yaml",
            {
                "tag": {"use_agent": True, "use_cache": False},
                "check": {"use_agent": True},
                "themes": {"use_agent": True, "output_dir": TRENDS_OUT},
                "write": {"output_dir": TRENDS_OUT},
            },
        ),
    ],
)
def test_a_model_that_always_fails_leaves_the_rules_to_finish_the_run(
    usecase: str, overrides: dict[str, dict[str, Any]], keep_data: None
) -> None:
    if usecase == "trends.yaml" and not (ROOT / "data/out/live").is_dir():
        pytest.skip("needs the saved collection in data/out/live")
    result = run_usecase(
        ROOT / "usecase" / usecase,
        data_dir=DATA_IN,
        overrides=overrides,
        model=FakeModel([]),  # every call raises ModelError
        dry_run=True,
        unattended=True,
        write_record=False,
        log=lambda _line: None,
    )
    assert result.record.status == "ok", result.record.error
