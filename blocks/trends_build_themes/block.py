"""trends_build_themes: trend_themes.csv, the themes the FAST pipeline reads, one row for each theme of each region.

Each theme must be a row of theme_mapping.csv (the hand-written list of themes with their archive genres and story words). A theme with no row there is not written and is named in the summary, so the FAST pipeline never meets a theme it cannot map to titles.
Evergreen themes (rows of theme_mapping.csv marked `evergreen`, with their own description) are added to every region below the real themes,
with origin `archive`: they give a channel whose genre no trend touches (comedy) titles to plan on. Their source stays `trends`, so the schedule plans them like any trend theme.
Columns: rank, region, theme, description, score, people, origin, event_kinds, latest_event_date, source.
The description is a plain sentence from the agent; without one the saved description of the same theme is kept, else it stays empty.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from contract.block import Block, BlockContext, BlockResult

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scout.themes import Record, aggregate, describe  # noqa: E402

COLUMNS = [
    "rank",
    "region",
    "theme",
    "description",
    "score",
    "people",
    "origin",
    "event_kinds",
    "latest_event_date",
    "source",
]


class Settings(BaseModel):
    output_dir: str = Field(
        default="data/out/trend",
        description="The folder trend_themes.csv is written to (inside data/out/).",
    )
    mapping_file: str = Field(
        default="data/out/trend/theme_mapping.csv",
        description="The hand-written list of themes the pipeline may write, with their archive genres and story words.",
    )
    top_themes: int = Field(
        default=10,
        ge=1,
        le=50,
        description="Themes kept for each region, the best scores first.",
    )
    use_agent: bool = Field(
        default=True,
        description="Let the agent write each theme's description. Off: the saved description is kept.",
    )
    evergreen: bool = Field(
        default=True,
        description="Add the evergreen themes of theme_mapping.csv below the real ones.",
    )


class BuildThemesInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    regions: list[str]
    records: list[Record]
    topics: list[dict[str, str]]
    events: list[dict[str, str]]


class BuildThemesOutput(BaseModel):
    path: str
    rows: int
    unmapped: list[str]
    summary: str


def read(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def person_types(topics: list[dict[str, str]]) -> dict[str, str]:
    """A person's name (or alias) -> the kind of person the collection found: actor, politician, business, other."""
    found: dict[str, str] = {}
    for t in topics:
        if t.get("category") == "person":
            for name in [t["canonical_name"], t["topic_name"]] + [
                a
                for a in t.get("aliases", "").strip("[]").replace('"', "").split(", ")
                if a
            ]:
                found[name] = t.get("person_type") or "other"
    return found


class TrendsBuildThemes(Block[BuildThemesInput, BuildThemesOutput]):
    name = "trends_build_themes"
    input_model = BuildThemesInput
    output_model = BuildThemesOutput
    settings_model = Settings

    def run(
        self, inputs: BuildThemesInput, ctx: BlockContext
    ) -> BlockResult[BuildThemesOutput]:
        s = Settings.model_validate(ctx.settings)
        folder = (ROOT / s.output_dir).resolve()
        if (
            folder != ROOT / "data" / "out"
            and ROOT / "data" / "out" not in folder.parents
        ):
            raise ValueError(f"{s.output_dir} is outside data/out")
        mapping = {m["theme"]: m for m in read(ROOT / s.mapping_file)}
        if not mapping:
            raise FileNotFoundError(
                f"{s.mapping_file} is missing or empty: it lists the themes the pipeline may write"
            )
        saved = {
            (r["region"], r["theme"]): r["description"]
            for r in read(folder / "trend_themes.csv")
        }
        types = person_types(inputs.topics)
        vocab = sorted(
            {
                w.strip()
                for m in mapping.values()
                for w in m["story_words"].split(";")
                if w.strip()
            }
        )
        rows: list[dict[str, object]] = []
        unmapped: set[str] = set()
        for region in inputs.regions:
            mine = [r for r in inputs.records if r.region == region]
            found = aggregate(mine, region)[: s.top_themes]
            unmapped |= {r["theme"] for r in found if r["theme"] not in mapping}
            found = [r for r in found if r["theme"] in mapping]
            if s.use_agent and ctx.model is not None and found:
                describe(found, mine, ctx.model, vocab)
            for r in found:
                ids = set(r["_ids"])
                mentions = [x for x in mine if x.record in ids]
                ev = [
                    e
                    for e in inputs.events
                    if e.get("topic_id") in {x.topic_id for x in mentions}
                ]
                counts: dict[str, int] = {}
                for x in mentions:
                    counts[x.source.replace(" list", "")] = (
                        counts.get(x.source.replace(" list", ""), 0) + 1
                    )
                rows.append(
                    {
                        "region": region, "theme": r["theme"], "score": r["score"],
                        "description": r.get("description") or saved.get((region, r["theme"]), ""),
                        "people": "; ".join(f"{n}:{types.get(n, 'other')}" for n in r["names"]),
                        "origin": "; ".join(k for k, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))),
                        "event_kinds": "; ".join(sorted({e["event_kind"] for e in ev if e.get("event_kind")})),
                        "latest_event_date": max((e.get("event_start", "") for e in ev), default=""), "source": "trends",
                    }
                )  # fmt: skip
        if s.evergreen:
            for region in inputs.regions:
                have = {str(r["theme"]) for r in rows if r["region"] == region}
                floor = min(
                    (float(str(r["score"])) for r in rows if r["region"] == region),
                    default=50.0,
                )
                extra = [
                    m
                    for m in mapping.values()
                    if m.get("evergreen") == "yes" and m["theme"] not in have
                ]
                for i, m in enumerate(extra):
                    rows.append({"region": region, "theme": m["theme"], "score": round(max(floor - 3 - i * 2, 1.0), 1), "description": m.get("description", ""), "people": "", "origin": "archive", "event_kinds": "", "latest_event_date": "", "source": "trends"})  # fmt: skip
        rows.sort(
            key=lambda r: (-float(str(r["score"])), str(r["region"]), str(r["theme"]))
        )
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / "trend_themes.csv"
        with target.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
            w.writeheader()
            for i, r in enumerate(rows, 1):
                w.writerow({**r, "rank": i})
        summary = f"{len(rows)} themes written to {target.relative_to(ROOT)}" + (
            f"; not in theme_mapping.csv and left out: {', '.join(sorted(unmapped))}"
            if unmapped
            else ""
        )
        ctx.note(summary)
        return ctx.result(
            BuildThemesOutput(
                path=str(target.relative_to(ROOT)),
                rows=len(rows),
                unmapped=sorted(unmapped),
                summary=summary,
            )
        )
