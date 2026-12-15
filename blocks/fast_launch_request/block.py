"""fast_launch_request: the launch JSON of every channel that passed its checks, written to the outbox once the launch is approved.

The packages come from launch.py in this folder: the week, the ads with their revenue and cost, the rights of every title on air, and the checks a
channel must pass (a valid week, a film opening each weekend, revenue above cost). A channel that fails a check is held back and named with
its reasons. The block needs approval: a dry run only records the files it would write, a live run asks, and the website approves channel by
channel (POST /api/media/fast/{ws}/launch/approve), which writes the same files.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from contract.block import Block, BlockContext, BlockResult

from . import launch

ROOT = Path(__file__).resolve().parents[2]


class LaunchRequestInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workspace: str
    channels: list[str]


class LaunchRequestOutput(BaseModel):
    workspace: str
    ready: list[str]
    held_back: dict[str, list[str]]
    files: list[str]
    summary: str


class FastLaunchRequest(Block[LaunchRequestInput, LaunchRequestOutput]):
    name = "fast_launch_request"
    input_model = LaunchRequestInput
    output_model = LaunchRequestOutput

    def run(
        self, inputs: LaunchRequestInput, ctx: BlockContext
    ) -> BlockResult[LaunchRequestOutput]:
        ws = ROOT / inputs.workspace
        ws_id = Path(inputs.workspace).name
        ready, held, files = [], {}, []
        for cid in inputs.channels:
            pkg = launch.package(ws, cid)
            if not pkg["ready"]:
                held[cid] = pkg["reasons"]
                continue
            approval = {
                "approved_by": "the run's approval",
                "approved_at": datetime.now(UTC).isoformat(timespec="seconds"),
                "workspace": ws_id,
                "results_digest": launch.digest(ws, cid),
            }
            name = launch.file_name(ws_id, cid, pkg["launch_week"]["first_day"])
            if ctx.outbox is not None:
                ctx.outbox.write(
                    name, json.dumps({**pkg, "approval": approval}, indent=2) + "\n"
                )
            ready.append(cid)
            files.append(name)
        summary = (
            f"{len(ready)} channels ready to launch ({', '.join(ready) or 'none'}); "
            + (
                "held back: "
                + "; ".join(f"{c}: {' / '.join(r)}" for c, r in held.items())
                if held
                else "none held back"
            )
        )
        ctx.note(summary)
        return ctx.result(
            LaunchRequestOutput(
                workspace=inputs.workspace,
                ready=ready,
                held_back=held,
                files=files,
                summary=summary,
            )
        )
