"""trends_write: trends.csv, one row for each record that has a theme (or was avoided).

The only file the Trends pipeline writes. The columns are the ones the FAST pipeline and the Studio already read:
record, region, source, theme, title, movie, names, views, interest, searches, date, check, origin.
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from contract.block import Block, BlockContext, BlockResult

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scout.themes import Record, write_trends_csv  # noqa: E402


class Settings(BaseModel):
    output_dir: str = Field(
        default="data/out/trend",
        description="The folder trends.csv is written to (inside data/out/).",
    )
    file_name: str = Field(
        default="trends.csv",
        pattern=r"^[A-Za-z0-9_\-]+\.csv$",
        description="The name of the file.",
    )


class WriteInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    records: list[Record]


class WriteOutput(BaseModel):
    path: str
    rows: int
    summary: str


class TrendsWrite(Block[WriteInput, WriteOutput]):
    name = "trends_write"
    input_model = WriteInput
    output_model = WriteOutput
    settings_model = Settings

    def run(self, inputs: WriteInput, ctx: BlockContext) -> BlockResult[WriteOutput]:
        s = Settings.model_validate(ctx.settings)
        folder = (ROOT / s.output_dir).resolve()
        if (
            folder != ROOT / "data" / "out"
            and (ROOT / "data" / "out") not in folder.parents
        ):
            raise ValueError(f"{s.output_dir} is outside data/out")
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / s.file_name
        rows = write_trends_csv(inputs.records, target)
        by = Counter(r.source for r in inputs.records if r.themes or r.avoided)
        summary = f"{rows} rows written to {target.relative_to(ROOT)}: " + ", ".join(
            f"{n} {k}" for k, n in sorted(by.items())
        )
        ctx.note(summary)
        return ctx.result(
            WriteOutput(path=str(target.relative_to(ROOT)), rows=rows, summary=summary)
        )
