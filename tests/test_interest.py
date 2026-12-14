"""scout.interest: Google Trends interest on one scale for all topics, and the top lists built from it."""

from __future__ import annotations

import json
from typing import Any

from scout.interest import Item, collect, parse_summary


def _answer(levels: dict[str, float]) -> str:
    """A Trendzeist answer in which each keyword holds a flat level, over the last 8 days."""
    points = [
        {"date": f"2026-12-{d:02d}", "values": dict(levels)} for d in range(3, 11)
    ]
    summary = {
        k: {
            "available": True,
            "mean": v,
            "latest": v,
            "peak": v,
            "peak_date": "2026-12-10",
            "direction": "steady",
        }
        for k, v in levels.items()
    }
    return json.dumps({"points": points, "summary": summary})


def test_the_week_is_the_mean_of_the_last_seven_days_of_the_curve() -> None:
    points = [
        {"date": f"2026-12-{d:02d}", "values": {"a": 10.0 if d < 5 else 50.0}}
        for d in range(1, 11)
    ]
    got = parse_summary(
        json.dumps(
            {
                "points": points,
                "summary": {
                    "a": {"available": True, "mean": 1, "latest": 50, "peak": 50}
                },
            }
        )
    )
    assert (
        got["a"]["week"] == (10 * 1 + 50 * 6) / 7
    )  # 4-10 December: one day at 10, six at 50


def test_topics_asked_in_different_batches_end_up_on_one_scale() -> None:
    # Google scales every query to its own peak: the anchor is 50 in the first query and 25 in the second, so the
    # second batch's numbers must be doubled before they are compared with the first batch's
    levels = {"A": 50.0, "B": 20.0, "C": 10.0, "D": 5.0, "E": 5.0, "F": 40.0, "G": 8.0}
    scale = {"first": 1.0, "second": 0.5}
    seen: list[list[str]] = []

    def call(tool: str, args: dict[str, Any]) -> str:
        keys = args["keywords"]
        seen.append(keys)
        k = scale["first" if len(seen) == 1 else "second"]
        return _answer({name: levels[name] * k for name in keys})

    items = [Item(f"T{n}", n, 100 - i) for i, n in enumerate("ABCDEFG")]
    got = {r["query"]: r for r in collect(call, items, log=lambda _t: None)}
    assert len(seen) == 2 and seen[1][0] == "A" and len(seen[0]) == 5
    assert (
        got["F"]["interest_latest"] == got["A"]["interest_latest"] * 40 / 50
    )  # 40 against the anchor's 50
    assert got["A"]["interest_latest"] == 100.0 and all(
        r["comparable"] == "yes" for r in got.values()
    )


def test_a_batch_google_refused_leaves_its_topics_without_a_number() -> None:
    calls = [0]

    def call(tool: str, args: dict[str, Any]) -> str | None:
        calls[0] += 1
        return _answer({k: 10.0 for k in args["keywords"]}) if calls[0] == 1 else None

    items = [Item(f"T{n}", n, 100 - i) for i, n in enumerate("ABCDEFG")]
    got = {r["query"] for r in collect(call, items, log=lambda _t: None)}
    assert got == {"A", "B", "C", "D", "E"}
