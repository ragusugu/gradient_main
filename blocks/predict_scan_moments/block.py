"""predict_scan_moments: moments the festival table misses (big sports, elections, school holidays), asked of the model.

Runs after predict_build_events. It reads data/out/predict/events.csv, asks the model once for the moments of the chosen state and
language in the look-ahead window, and appends the ones that are new. Each added row says why in its note. Off by default: with the
model off, or when the call fails, events.csv is left as it is, so the pipeline still runs offline with the same result.
"""

from __future__ import annotations

import csv
import json
from datetime import date, timedelta
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from contract.block import Block, BlockContext, BlockResult
from contract.model import ModelError

ROOT = Path(__file__).resolve().parents[2]
COLUMNS = [
    "event_id",
    "date",
    "end_date",
    "name",
    "kind",
    "language",
    "state",
    "suggested_note",
]
SYSTEM = (
    "You plan themed film channels. For one state and language and a date window, list the moments that change what people watch and "
    "that a festival table may miss: big sports events, elections and major news, school holidays and long weekends, award shows and "
    "film events, remembrance days. Only list a moment you are confident falls on that exact date. Give one plain sentence as the "
    "reason. Do not estimate how big the effect is. If nothing is certain, return an empty list."
)


class Settings(BaseModel):
    data_dir: str = Field(
        default="data/out",
        description="The data folder: in/ (meta.json is read) and predict/ (events.csv is read and added to).",
    )
    use_model: bool = Field(
        default=False,
        description="Ask the model for the extra moments. Off: events.csv is left as it is.",
    )
    weeks_ahead: int = Field(
        default=12,
        ge=1,
        le=52,
        description="How many weeks after the launch week the model is asked about.",
    )
    refresh: bool = Field(
        default=False,
        description="Ask the model again. Off: the saved list (predict/moments_model.csv) is used, so every run adds the same moments. Edit or delete rows there to correct them.",
    )
    max_moments: int = Field(
        default=10, ge=1, le=50, description="The most moments added in one run."
    )
    language: str = Field(default="ta", description="Language code of the channels.")
    state: str = Field(default="IN-TN", description="State code of the channels.")


class ScanInput(BaseModel):
    """No inputs: it reads events.csv, which predict_build_events wrote just before."""

    model_config = ConfigDict(extra="forbid")


class ScanOutput(BaseModel):
    added: int
    path: str
    summary: str


class _Moment(BaseModel):
    date: date
    name: str
    kind: Literal[
        "sports", "election", "school holiday", "awards", "remembrance", "news"
    ] = "news"
    reason: str = ""


class _Reply(BaseModel):
    moments: list[_Moment]


def words(text: str) -> set[str]:
    return {w for w in text.lower().replace("-", " ").split() if len(w) > 2}


def is_known(m: _Moment, rows: list[dict[str, str]]) -> bool:
    """Same day (give or take one) and a shared word with a row already there."""
    for r in rows:
        near = abs((date.fromisoformat(r["date"]) - m.date).days) <= 1
        if near and words(m.name) & words(r["name"]):
            return True
    return False


class PredictScanMoments(Block[ScanInput, ScanOutput]):
    name = "predict_scan_moments"
    input_model = ScanInput
    output_model = ScanOutput
    settings_model = Settings

    def run(self, inputs: ScanInput, ctx: BlockContext) -> BlockResult[ScanOutput]:
        s = Settings.model_validate(ctx.settings)
        data = (ROOT / s.data_dir).resolve()
        if data != ROOT / "data" / "out" and ROOT / "data" / "out" not in data.parents:
            raise ValueError(f"{s.data_dir} is outside data/out")
        target = data / "predict" / "events.csv"
        path = str(target.relative_to(ROOT))
        with target.open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        found: list[_Moment] = []
        saved = data / "predict" / "moments_model.csv"
        if not s.use_model:
            summary = "use_model is off: events.csv left as it is"
        elif saved.is_file() and not s.refresh:
            with saved.open(encoding="utf-8", newline="") as f:
                found = [_Moment(**r) for r in csv.DictReader(f)]
            found = [m for m in found if not is_known(m, rows)]
            summary = f"{len(found)} moments from the saved list {saved.relative_to(ROOT)} (refresh asks the model again)"
        elif ctx.model is None:
            summary = (
                "use_model is on but no model is configured: events.csv left as it is"
            )
        else:
            as_of = date.fromisoformat(
                json.loads((data / "in" / "meta.json").read_text(encoding="utf-8"))[
                    "as_of_date"
                ]
            )
            start = as_of + timedelta(days=7)
            end = start + timedelta(weeks=s.weeks_ahead)
            try:
                reply = ctx.model.complete(
                    [
                        {"role": "system", "content": SYSTEM},
                        {
                            "role": "user",
                            "content": f"State: {s.state}\nLanguage: {s.language}\nFrom {start} to {end}.\n"
                            f"Already listed (do not repeat): {'; '.join(r['name'] for r in rows[:60])}",
                        },
                    ],
                    schema=_Reply,
                    max_tokens=2000,
                    purpose=f"extra moments for {s.state}",
                )
                found = [
                    m
                    for m in reply.parsed.moments
                    if start <= m.date <= end
                    and m.name.strip()
                    and not is_known(m, rows)
                ]
                found = found[: s.max_moments]
                with saved.open("w", encoding="utf-8", newline="") as f:
                    w = csv.DictWriter(
                        f,
                        fieldnames=["date", "name", "kind", "reason"],
                        lineterminator="\n",
                    )
                    w.writeheader()
                    w.writerows(
                        {
                            "date": m.date.isoformat(),
                            "name": m.name.strip(),
                            "kind": m.kind,
                            "reason": m.reason.strip(),
                        }
                        for m in found
                    )
                summary = f"{len(found)} moments added by the model, saved to {saved.relative_to(ROOT)}"
            except ModelError as exc:
                summary = f"the model stopped ({exc}): events.csv left as it is"
        if found:
            for m in found:
                rows.append(
                    {
                        "event_id": "",
                        "date": m.date.isoformat(),
                        "end_date": m.date.isoformat(),
                        "name": m.name.strip(),
                        "kind": f"{m.kind} (model)",  # the report shows where the event came from
                        "language": s.language,
                        "state": s.state,
                        "suggested_note": f"{m.reason.strip()}".strip(),
                    }
                )
            rows.sort(key=lambda r: (r["date"], r["name"]))
            with target.open("w", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
                w.writeheader()
                for i, r in enumerate(rows, 1):
                    w.writerow({**r, "event_id": f"E{i:03d}"})
        ctx.note(summary)
        return ctx.result(ScanOutput(added=len(found), path=path, summary=summary))
