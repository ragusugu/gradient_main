"""Removes trend themes that have nothing to do with movies and episodes, in two stages, and records how and when.

Stage 1 (code)   the keyword categories of in/drop_categories.json (natural disaster, accident and crime news, finance and
                 markets, weather) look at each theme's name and description.
Stage 2 (agent)  a model reads the name, description and people of the themes that passed stage 1 and answers keep or drop
                 with a category and a reason (one call for all of them).
Film evidence (an actor or director among the people, or at least `min_film_records` records naming a film) keeps a theme at
stage 1 that the categories would drop. At stage 2 the agent decides alone: if it says drop, the theme is removed. If there is
no model, or the call fails, stage 2 is skipped and stage 1 decides.

Each stage saves its own file, named with the stage as suffix, so it can be checked:
  out/theme_filter_stage1.csv  every theme with the code decision (pass or drop), category, reason and film evidence
  out/theme_filter_stage2.csv  the themes that passed stage 1 with the agent decision and the final keep or drop; it also
                               carries each theme's archive_genres and story_words (from trend/theme_mapping.csv), so the
                               movie split needs this file and the titles only
Each removal is appended to out/history.csv (theme, stage, category, how it was removed, film evidence, date), so runs can be compared later.

    python tests/code-test/theme_filter.py [--rules-only]
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

from pydantic import BaseModel

from contract.model import Model, ModelError  # noqa: E402
from fastlib import calendar_themes  # noqa: E402
from fastlib.paths import setting_file
from fastlib.prompt_loader import fill_prompt, load_prompt  # noqa: E402
from fastlib.schedule_settings import load_settings  # noqa: E402
from fastlib.stages import stage_path
from usecase.model_adapters import make_model  # noqa: E402

HERE = Path(__file__).parent
DATA = HERE.parent / "data" / "out"
STAGE1_COLUMNS = [
    "rank",
    "theme",
    "source",
    "windows",
    "description",
    "people",
    "stage1",
    "stage1_category",
    "stage1_reason",
    "film_evidence",
]
STAGE2_COLUMNS = [
    "rank",
    "theme",
    "source",
    "windows",
    "description",
    "people",
    "archive_genres",
    "story_words",
    "film_evidence",
    "stage2",
    "stage2_category",
    "stage2_reason",
    "final",
    "final_reason",
]
HISTORY_COLUMNS = [
    "theme",
    "removed_at_stage",
    "category",
    "how_removed",
    "film_evidence",
    "date",
]


class AgentAnswer(BaseModel):
    theme: str
    keep: bool
    category: str
    reason: str


class AgentAnswers(BaseModel):
    answers: list[AgentAnswer]


def words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def film_evidence(
    theme: dict[str, str], records: list[dict[str, str]], config: dict
) -> list[str]:
    """What ties the theme to film: actors and directors among its people, and films named in its records."""
    pairs = [p.rsplit(":", 1) for p in theme.get("people", "").split(";") if ":" in p]
    found = [
        f"{n.strip()} ({r.strip()})"
        for n, r in pairs
        if r.strip() in config["film_roles"]
    ]
    films = Counter(
        r["movie"]
        for r in records
        if r["movie"] and theme["theme"] in {t.strip() for t in r["theme"].split(";")}
    )
    if sum(films.values()) >= config["min_film_records"]:
        found.append("records name " + ", ".join(f for f, _ in films.most_common(3)))
    return found


def stage1(theme: dict[str, str], config: dict) -> tuple[str, str]:
    """(category, reason) of the first drop category that matches, or ("", "") when none does."""
    seen = words(f"{theme['theme']} {theme.get('description', '')}")
    for category, keywords in config["drop"].items():
        hit = sorted(seen & set(keywords))
        if hit:
            return category, f"matches {category}: {', '.join(hit)}"
    return "", ""


def ask_agent(
    model: Model,
    themes: list[dict[str, str]],
    config: dict,
    template: str | None = None,
) -> dict[str, AgentAnswer]:
    lines = "\n".join(
        f"- {t['theme']} | {t.get('description', '')} | people: {t.get('people') or 'none'} | source: {t.get('source', 'trends')}"
        for t in themes
    )
    categories = ", ".join(config["drop"])
    system = (
        fill_prompt(template, "theme_filter_agent", categories=categories)
        if template
        else load_prompt("theme_filter_agent", categories=categories)
    )
    reply = model.complete(
        [{"role": "system", "content": system}, {"role": "user", "content": lines}],
        schema=AgentAnswers,
        purpose="theme filter",
    )
    return {a.theme: a for a in reply.parsed.answers}


def filter_themes(
    themes: list[dict[str, str]],
    records: list[dict[str, str]],
    config: dict,
    model: Model | None = None,
    template: str | None = None,
) -> tuple[list[dict[str, str]], list[str]]:
    """One row per theme (the columns of both stage files) and notes on what could not be done."""
    notes: list[str] = []
    rows: list[dict[str, str]] = []
    for th in themes:
        category, reason = stage1(th, config)
        evidence = "; ".join(film_evidence(th, records, config))
        drop = bool(category) and not evidence
        rows.append({
            "rank": th["rank"], "theme": th["theme"], "source": th.get("source", "trends"), "windows": th.get("windows", ""), "description": th.get("description", ""), "people": th.get("people", ""),
            "archive_genres": th.get("archive_genres", ""), "story_words": th.get("story_words", ""),
            "stage1": "drop" if drop else "pass", "stage1_category": category, "film_evidence": evidence,
            "stage1_reason": reason if drop else (f"would drop as {category}, kept by film evidence" if category else "no drop category matches"),
            "stage2": "not asked" if drop else "skipped", "stage2_category": "", "stage2_reason": "",
        })  # fmt: skip
    asked = [t for t, r in zip(themes, rows, strict=True) if r["stage1"] == "pass"]
    answers: dict[str, AgentAnswer] = {}
    if model is not None and asked:
        try:
            answers = ask_agent(model, asked, config, template)
        except (ModelError, ValueError) as exc:
            notes.append(f"agent unavailable, stage 1 decides alone: {exc}")
    for r in rows:
        a = answers.get(r["theme"])
        if r["stage1"] == "pass" and a is not None:
            r["stage2"] = "keep" if a.keep else "drop"  # what the agent says is final
            r["stage2_category"], r["stage2_reason"] = a.category, a.reason
        keep = r["stage1"] == "pass" and r["stage2"] in ("keep", "skipped")
        r["final"] = "keep" if keep else "drop"
        r["final_reason"] = (
            ""
            if keep
            else (r["stage1_reason"] if r["stage1"] == "drop" else r["stage2_reason"])
        )
    return rows, notes


def history_rows(rows: list[dict[str, str]], when: datetime) -> list[dict[str, str]]:
    """One row for each theme removed in this run: at which stage, in which category and how, and when."""
    out = []
    for r in rows:
        if r["final"] == "drop":
            by_code = r["stage1"] == "drop"
            out.append({
                "theme": r["theme"], "removed_at_stage": "1 code" if by_code else "2 agent",
                "category": r["stage1_category"] if by_code else r["stage2_category"],
                "how_removed": r["stage1_reason"] if by_code else r["stage2_reason"],
                "film_evidence": r["film_evidence"], "date": when.strftime("%Y-%m-%d %H:%M"),
            })  # fmt: skip
    return out


def write_stage_files(rows: list[dict[str, str]], out: Path) -> None:
    """The stage 1 file has every theme; the stage 2 file only the themes that passed stage 1 (the agent saw only those)."""
    write_csv(
        stage_path(out, "theme_filter_stage1.csv"),
        STAGE1_COLUMNS,
        [{k: r[k] for k in STAGE1_COLUMNS} for r in rows],
    )
    write_csv(
        stage_path(out, "theme_filter_stage2.csv"),
        STAGE2_COLUMNS,
        [{k: r[k] for k in STAGE2_COLUMNS} for r in rows if r["stage1"] == "pass"],
    )


def write_csv(
    path: Path, columns: list[str], rows: list[dict[str, str]], append: bool = False
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fresh = not append or not path.exists() or path.stat().st_size == 0
    with path.open("a" if append else "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns, lineterminator="\n")
        if fresh:
            w.writeheader()
        w.writerows(rows)


def load_env(path: Path) -> dict[str, str]:
    """KEY=value lines of a .env file, without touching the process environment."""
    env: dict[str, str] = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, _, value = line.partition("=")
                env[key.strip()] = value.strip().strip("'\"")
    return env


def sync_mapping(src: Path = DATA / "in", out: Path = DATA / "output") -> None:
    """Copies archive_genres and story_words of trend/theme_mapping.csv into the saved stage 2 file, so a change of the mapping
    reaches stage 3 without asking the agent again."""
    mapping = {
        r["theme"]: r
        for r in calendar_themes.read(calendar_themes.TREND / "theme_mapping.csv")
    }
    path = stage_path(out, "theme_filter_stage2.csv")
    rows = calendar_themes.read(path)
    for r in rows:
        m = mapping.get(r["theme"])
        if m:
            r["archive_genres"], r["story_words"] = (
                m["archive_genres"],
                m["story_words"],
            )
    write_csv(path, STAGE2_COLUMNS, rows)


def run(
    rules_only: bool = False,
    only_new: bool = False,
    src: Path = DATA / "in",
    out: Path = DATA / "output",
    model: Model | None = None,
    template: str | None = None,
) -> list[dict[str, str]]:
    """Stages 1 and 2: reads the trend/ files and the calendar themes, writes out/theme_filter_stage1.csv, out/theme_filter_stage2.csv
    and out/history.csv. With `only_new` the saved stage files are kept and only the themes not in them yet (new calendar themes)
    go through the filter and are added, so the earlier decisions of the agent do not change."""
    config = json.loads(
        (setting_file(src, "drop_categories.json")).read_text(encoding="utf-8")
    )
    with (calendar_themes.TREND / "trend_themes.csv").open(
        encoding="utf-8", newline=""
    ) as f:
        themes = [r for r in csv.DictReader(f) if r["theme"]]
    meta = json.loads((src / "meta.json").read_text(encoding="utf-8"))
    first_day = date.fromisoformat(meta["as_of_date"]) + timedelta(
        days=meta["params"]["launch_offset_days"]
    )
    themes += calendar_themes.load(
        src,
        first_day,
        load_settings(setting_file(src, "schedule_settings.json")),
        1 + max((int(t["rank"]) for t in themes), default=0),
    )
    with (calendar_themes.TREND / "theme_mapping.csv").open(
        encoding="utf-8", newline=""
    ) as f:
        mapping = {r["theme"]: r for r in csv.DictReader(f)}
    themes = [
        {
            **th,
            **{k: v for k, v in mapping.get(th["theme"], {}).items() if k != "theme"},
        }
        for th in themes
    ]
    saved1 = stage_path(out, "theme_filter_stage1.csv")
    saved2 = stage_path(out, "theme_filter_stage2.csv")
    if only_new:
        have = {r["theme"] for r in calendar_themes.read(saved1)}
        themes = [th for th in themes if th["theme"] not in have]
        if not themes:
            print("no new themes")
            return []
    with (calendar_themes.TREND / "trends.csv").open(encoding="utf-8", newline="") as f:
        records = [r for r in csv.DictReader(f) if r["origin"] != "dummy"]
    if rules_only:
        model = None
    elif model is None:
        model = make_model(load_env(HERE.parent / ".env"))
    rows, notes = filter_themes(themes, records, config, model, template)
    removed = history_rows(rows, datetime.now())
    if only_new:
        old1, old2 = calendar_themes.read(saved1), calendar_themes.read(saved2)
        fill = {"source": "trends", "windows": ""}
        write_csv(
            saved1,
            STAGE1_COLUMNS,
            [fill | r for r in old1]
            + [{k: r[k] for k in STAGE1_COLUMNS} for r in rows],
        )
        write_csv(
            saved2,
            STAGE2_COLUMNS,
            [fill | r for r in old2]
            + [
                {k: r[k] for k in STAGE2_COLUMNS} for r in rows if r["stage1"] == "pass"
            ],
        )
    else:
        write_stage_files(rows, out)
    write_csv(stage_path(out, "history.csv"), HISTORY_COLUMNS, removed, append=True)
    print("model:", model.label if model else "none (stage 1 only)")
    print(
        f"kept {sum(r['final'] == 'keep' for r in rows)}, removed {len(removed)} -> out/theme_filter_stage1.csv, out/theme_filter_stage2.csv, out/history.csv"
    )
    for r in removed:
        print(
            f"  removed {r['theme']:16} {r['removed_at_stage']:8} {r['category']:22} {r['how_removed']}"
        )
    for n in notes:
        print("note:", n)
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    ap.add_argument(
        "--rules-only", action="store_true", help="stage 1 only, no model call"
    )
    ap.add_argument(
        "--only-new",
        action="store_true",
        help="keep the saved stage files, filter only the themes not in them",
    )
    a = ap.parse_args()
    run(a.rules_only, a.only_new)
