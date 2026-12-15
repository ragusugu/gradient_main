from __future__ import annotations

import json
from pathlib import Path

from contract.block import make_context
from contract.store import Outbox

from .block import FastLaunchRequest, LaunchRequestInput


def run(outbox: Outbox):
    inputs = LaunchRequestInput(workspace="data/out", channels=["FC01", "FC02"])
    ctx = make_context()
    ctx.outbox = outbox
    return FastLaunchRequest().run(inputs, ctx)


def test_a_dry_run_only_plans_the_files(tmp_path: Path) -> None:
    box = Outbox(tmp_path, dry_run=True)
    out = run(box).output
    assert out.ready == ["FC01", "FC02"] and out.held_back == {}
    assert (
        list(tmp_path.iterdir()) == []
        and [e.kind for e in box.events] == ["planned_file_write"] * 2
    )


def test_an_approved_run_writes_one_json_for_each_ready_channel(tmp_path: Path) -> None:
    out = run(Outbox(tmp_path, dry_run=False)).output
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(out.files)
    saved = json.loads((tmp_path / out.files[0]).read_text())
    assert (
        saved["channel_id"] == "FC01"
        and saved["approval"]["results_digest"]
        and saved["checks"]["week_valid"]
    )
