from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from . import schedule_week as sw


class Week:
    days = 1
    first_day = date(2026, 12, 13)

    def __init__(self) -> None:
        self.committed: list[Any] = []

    def check_day(self, day: int, items: Any) -> dict[str, Any]:
        return {"ok": True, "errors": [], "rows": []}

    def commit(self, rows: Any) -> None:
        self.committed.append(rows)


def test_a_day_the_rules_build_validly_is_not_asked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[int] = []
    monkeypatch.setattr(
        sw, "fallback_day", lambda week, day, seed=0: ([], {"ok": True, "errors": []})
    )
    monkeypatch.setattr(sw, "agent_day", lambda *a, **k: asked.append(1) or ([], 1, []))
    log = sw.plan_week(Week(), [], object(), "p", only_unclear=True)  # type: ignore[arg-type]
    assert (
        asked == [] and log[0]["source"] == "fallback" and log[0]["agent_attempts"] == 0
    )


def test_a_day_the_rules_cannot_build_is_asked_and_off_asks_every_day(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[int] = []
    monkeypatch.setattr(
        sw,
        "fallback_day",
        lambda week, day, seed=0: ([], {"ok": False, "errors": ["gap"]}),
    )
    monkeypatch.setattr(sw, "agent_day", lambda *a, **k: asked.append(1) or ([], 1, []))
    sw.plan_week(Week(), [], object(), "p", only_unclear=True)  # type: ignore[arg-type]
    assert asked == [1]
    monkeypatch.setattr(
        sw, "fallback_day", lambda week, day, seed=0: ([], {"ok": True, "errors": []})
    )
    sw.plan_week(Week(), [], object(), "p", only_unclear=False)  # type: ignore[arg-type]
    assert asked == [1, 1]
