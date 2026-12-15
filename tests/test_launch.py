"""The launch package, its limits, the approval file and the approve route."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from blocks.fast_launch_request import launch
from demo.media_api import fast_routes

WS = Path(__file__).resolve().parent.parent / "data/out"


def test_a_package_has_the_week_the_price_the_checks_and_the_rights() -> None:
    p = launch.package(WS, "FC01")
    assert p["ready"] and all(p["checks"].values()) and p["reasons"] == []
    assert p["cost_usd"] == 84000.0  # the November cost over 30 days, times 7
    assert p["profit_usd"] == round(p["revenue_usd"] - p["cost_usd"], 2)
    assert (
        p["schedule"]
        and p["rights"]
        and {r["title_id"] for r in p["rights"]}
        <= {a["title_id"] for a in p["schedule"]}
    )


def test_a_channel_that_fails_a_check_is_not_ready_and_says_why(tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    (ws / "in/channel").mkdir(parents=True)
    (ws / "in/channel/channels.csv").write_text(
        "channel_id,name,language,state,month,cost_usd\nFC09,Nine,ta,IN-TN,2026-11,9000000\n",
        encoding="utf-8",
    )
    p = launch.package(ws, "FC09")  # no stage files: no week
    assert not p["ready"] and "no week" in p["reasons"][0]
    with pytest.raises(ValueError):
        launch.approve(ws, "x", "FC09", "a@b.c", outbox=tmp_path / "out")


def test_approving_writes_one_json_and_a_change_of_the_results_makes_it_outdated(
    tmp_path: Path,
) -> None:
    path = launch.approve(WS, "fast", "FC01", "head@example.test", outbox=tmp_path)
    saved = json.loads(path.read_text())
    assert (
        path.name == "launch_fast_FC01_2026-12-13.json"
        and saved["approval"]["approved_by"] == "head@example.test"
    )
    pkg = launch.package(WS, "FC01")
    now = launch.digest(WS, "FC01")
    assert launch.approval_of("fast", pkg, now, outbox=tmp_path)["outdated"] is False
    assert (
        launch.approval_of("fast", pkg, "changed", outbox=tmp_path)["outdated"] is True
    )
    assert (
        launch.approval_of("fast", launch.package(WS, "FC02"), "x", outbox=tmp_path)
        is None
    )


def client(role: str, monkeypatch: pytest.MonkeyPatch, outbox: Path) -> TestClient:
    monkeypatch.setattr(launch, "OUTBOX", outbox)
    app = FastAPI()
    fast_routes.register(app, lambda: {"email": "who@example.test", "role": role})
    return TestClient(app)


def test_the_table_lists_every_channel_and_only_the_programming_head_can_approve(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    author = client("author", monkeypatch, tmp_path)
    table = author.get("/api/media/fast/fast/launch?language=ta").json()
    assert not table["can_approve"] and [
        c["channel_id"] for c in table["channels"]
    ] == ["FC01", "FC02", "FC03", "FC04", "FC05"]
    assert all(
        c["ready"] and c["revenue_usd"] and c["approval"] is None
        for c in table["channels"]
    )
    assert (
        author.post(
            "/api/media/fast/fast/launch/approve", json={"channels": ["FC01"]}
        ).status_code
        == 403
    )
    assert list(tmp_path.iterdir()) == []

    head = client("programming_head", monkeypatch, tmp_path)
    done = head.post(
        "/api/media/fast/fast/launch/approve", json={"channels": ["FC01", "FC02"]}
    ).json()
    assert done["files"] == [
        "launch_fast_FC01_2026-12-13.json",
        "launch_fast_FC02_2026-12-13.json",
    ]
    rows = {
        c["channel_id"]: c
        for c in head.get("/api/media/fast/fast/launch?language=ta").json()["channels"]
    }
    assert (
        rows["FC01"]["approval"]["approved_by"] == "who@example.test"
        and rows["FC03"]["approval"] is None
    )
    assert (
        head.post(
            "/api/media/fast/fast/launch/approve", json={"channels": ["FC99"]}
        ).status_code
        == 404
    )
    assert (
        head.post(
            "/api/media/fast/nope/launch/approve", json={"channels": ["FC01"]}
        ).status_code
        == 404
    )
