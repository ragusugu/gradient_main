"""Each technique with and without it: runs a pipeline twice (or three times) with one setting changed and compares the results.

    make ablate                      # the free rows (agent off) and the rows that ask the model (needs MODEL_PROVIDER in .env)
    make ablate ARGS=--offline       # only the rows that need no model

Every run is a dry run on a throwaway folder (runs/_abl, data/out/_abl). Nothing committed changes: data/out/trend, data/out/predict
and the saved answers in data/out/live are put back afterwards. Writes research/ablation.md and research/ablation.json.
A row that asks the model is one run on one seed: read it as indicative, not as a measurement with an error bar.
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from usecase.model_adapters import make_model
from usecase.run import ROOT, RunResult, run_usecase

DATA_IN = ROOT / "data/out/in"
ABL = "runs/_abl"
ABL_DATA = "data/out/_abl"
KEEP = [ROOT / "data/out/trend", ROOT / "data/out/predict", ROOT / "data/out/live"]


def read(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def jload(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def run(
    usecase: str, overrides: dict[str, dict[str, Any]], agent: bool
) -> tuple[RunResult, float]:
    started = time.perf_counter()
    result = run_usecase(
        ROOT / "usecase" / usecase,
        data_dir=DATA_IN,
        overrides=overrides,
        model=make_model() if agent else None,
        dry_run=True,
        unattended=True,
        write_record=False,
        log=lambda _line: None,
    )
    return result, time.perf_counter() - started


def calls(result: RunResult) -> dict[str, Any]:
    made = [c for s in result.record.steps if s.record for c in s.record.model_calls]
    return {
        "model_calls": len(made),
        "tokens": sum(c.input_tokens + c.output_tokens for c in made),
    }


# --------------------------------------------------------------------------------------------- metrics of each pipeline


def fast_metrics(folder: str) -> dict[str, Any]:
    out = ROOT / folder / "output/stage6_schedule"
    sums = [jload(p) for p in sorted(out.glob("*_schedule_summary_stage6.json"))]
    peaks = [p for s in sums for p in s.get("weekend_peak_films", [])]
    return {
        "channels": len(sums),
        "weeks_valid": sum(
            bool(s["week_check"]["ok"] and s["all_days_ok"]) for s in sums
        ),
        "weekends_open_with_a_film": sum(bool(p["title_id"]) for p in peaks),
        "weekends": len(peaks),
        "days_by_agent": sum(s["days_by_agent"] for s in sums),
        "days_by_rules": sum(s["days_by_fallback"] for s in sums),
    }


def predict_metrics(folder: str, result: RunResult) -> dict[str, Any]:
    rows = [
        r
        for p in sorted((ROOT / folder / "predict").glob("*_event_themes_predict.csv"))
        for r in read(p)
    ]
    by_source: dict[str, int] = {}
    for r in rows:
        by_source[r["source"]] = by_source.get(r["source"], 0) + 1
    asked = getattr(result.outputs.get("agent"), "summary", "")
    return {
        "event_rows": len(rows),
        "with_a_theme": sum(bool(r["theme"]) for r in rows),
        "by_source": by_source,
        "agent_step": asked,
    }


def trends_metrics(folder: str) -> dict[str, Any]:
    rows = read(ROOT / folder / "trends.csv")
    checks: dict[str, int] = {}
    for r in rows:
        checks[r["check"]] = checks.get(r["check"], 0) + 1
    themes = read(ROOT / folder / "trend_themes.csv")
    return {
        "records": len(rows),
        "with_a_theme": sum(bool(r["theme"]) for r in rows),
        "english_title": sum(r["title"].isascii() for r in rows),
        "check_column": checks,
        "themes": len(themes),
        "themes_from_archive": sum(t.get("origin") == "archive" for t in themes),
    }


# --------------------------------------------------------------------------------------------------------------- rows

Variant = tuple[str, Callable[[], dict[str, Any]], bool]  # label, run, needs a model


def fast_variant(
    name: str, agent: bool, week: dict[str, Any]
) -> Callable[[], dict[str, Any]]:
    def go() -> dict[str, Any]:
        folder = f"{ABL}/fast_{name}"
        # only the week agent is varied: the filter and the ad planner stay on their rules
        result, secs = run(
            "usecase.yaml",
            {
                "filter": {"run_dir": folder, "use_agent": False},
                "week": {"use_agent": agent, **week},
                "ads": {"use_agent": False},
            },
            agent,
        )
        return {
            "status": result.record.status,
            "seconds": round(secs, 1),
            **calls(result),
            **fast_metrics(folder),
        }

    return go


def predict_variant(
    name: str, agent: bool, ask: dict[str, Any]
) -> Callable[[], dict[str, Any]]:
    def go() -> dict[str, Any]:
        folder = f"{ABL}/predict_{name}"
        result, secs = run(
            "predict.yaml",
            {
                "events": {"run_dir": folder, "source": f"{ABL}/fast_rules"},
                "scan": {"use_model": False},
                "agent": {"use_agent": agent, **ask},
            },
            agent,
        )
        return {
            "status": result.record.status,
            "seconds": round(secs, 1),
            **calls(result),
            **predict_metrics(folder, result),
        }

    return go


def trends_variant(
    name: str,
    agent: bool,
    tag: dict[str, Any],
    check: dict[str, Any],
    themes: dict[str, Any],
) -> Callable[[], dict[str, Any]]:
    def go() -> dict[str, Any]:
        out = f"{ABL_DATA}/trends_{name}"
        result, secs = run(
            "trends.yaml",
            {
                "tag": {"use_agent": agent, **tag},
                "check": {"use_agent": agent, **check},
                "themes": {"use_agent": agent, "output_dir": out, **themes},
                "write": {"output_dir": out},
            },
            agent,
        )
        return {
            "status": result.record.status,
            "seconds": round(secs, 1),
            **calls(result),
            **trends_metrics(out),
        }

    return go


def one_channel(agent: bool) -> Callable[[], dict[str, Any]]:
    """One channel's week from the rules-only workspace; with the agent, every day is asked and the whole run is counted (no call cap)."""

    def go() -> dict[str, Any]:
        base = ROOT / f"{ABL}/fast_rules"
        if not agent:
            doc = jload(
                base / "output/stage6_schedule/FC05_schedule_summary_stage6.json"
            )
            return {
                "status": "ok",
                "seconds": 0.0,
                "model_calls": 0,
                "tokens": 0,
                **channel_numbers(doc),
            }
        from blocks.fast_schedule_week import schedule_week

        work = ROOT / f"{ABL}/fast_fc05_agent"
        shutil.copytree(base, work, dirs_exist_ok=True)
        model = make_model()
        started = time.perf_counter()
        doc = schedule_week.main(
            "FC05", use_agent=True, model=model, src=work / "in", out=work / "output"
        )
        made = model.calls if model else []
        return {
            "status": "ok",
            "seconds": round(time.perf_counter() - started, 1),
            "model_calls": len(made),
            "tokens": sum(c.input_tokens + c.output_tokens for c in made),
            **channel_numbers(doc),
        }

    return go


def channel_numbers(doc: dict[str, Any]) -> dict[str, Any]:
    peaks = doc.get("weekend_peak_films", [])
    return {
        "channels": 1,
        "weeks_valid": int(bool(doc["week_check"]["ok"] and doc["all_days_ok"])),
        "weekends_open_with_a_film": sum(bool(p["title_id"]) for p in peaks),
        "weekends": len(peaks),
        "days_by_agent": doc["days_by_agent"],
        "days_by_rules": doc["days_by_fallback"],
    }


ROWS: list[tuple[str, str, list[Variant]]] = [
    (
        "Weekly schedule: one channel (FC05), a complete agent run",
        "fast",
        [
            ("rules only (agent off)", one_channel(False), False),
            ("agent asked for every day, no call cap", one_channel(True), True),
        ],
    ),
    (
        "Weekly schedule: who plans the days",
        "fast",
        [
            ("rules only (agent off)", fast_variant("rules", False, {}), False),
            ("agent plans every day", fast_variant("agent", True, {}), True),
            (
                "rules first, agent only for a day they cannot build",
                fast_variant("unclear", True, {"only_unclear": True}),
                True,
            ),
        ],
    ),
    (
        "Weekly schedule: every planned theme on every day",
        "fast",
        [
            ("on (default)", fast_variant("rules", False, {}), False),
            (
                "off",
                fast_variant("nodaily", False, {"every_theme_every_day": False}),
                False,
            ),
        ],
    ),
    (
        "Predict: who matches events to themes",
        "predict",
        [
            ("rules only (agent off)", predict_variant("rules", False, {}), False),
            (
                "agent asked about every event",
                predict_variant("all", True, {"only_unclear": False}),
                True,
            ),
            (
                "agent asked only about events the rules did not place",
                predict_variant("unclear", True, {"only_unclear": True}),
                True,
            ),
        ],
    ),
    (
        "Trends: second agent that checks the tags",
        "trends",
        [
            (
                "check off",
                trends_variant("nocheck", True, {}, {"use_agent": False}, {}),
                True,
            ),
            ("check on (default)", trends_variant("check", True, {}, {}, {}), True),
        ],
    ),
    (
        "Trends: saved answers for the tags",
        "trends",
        [
            (
                "saved answers used (default)",
                trends_variant(
                    "cache", True, {"use_cache": True}, {"use_agent": False}, {}
                ),
                True,
            ),
            (
                "saved answers ignored, the model tags every record",
                trends_variant(
                    "nocache", True, {"use_cache": False}, {"use_agent": False}, {}
                ),
                True,
            ),
        ],
    ),
    (
        "Trends: evergreen archive themes",
        "trends",
        [
            (
                "on (default)",
                trends_variant("evergreen", False, {}, {}, {"evergreen": True}),
                False,
            ),
            (
                "off",
                trends_variant("noevergreen", False, {}, {}, {"evergreen": False}),
                False,
            ),
        ],
    ),
]


def table(rows: list[tuple[str, dict[str, Any]]]) -> str:
    keys = [k for k in rows[0][1] if k not in ("status",)]
    lines = ["| Variant | " + " | ".join(keys) + " |", "|---|" + "---|" * len(keys)]
    for label, m in rows:
        lines.append(
            f"| {label} | " + " | ".join(str(m.get(k, "")) for k in keys) + " |"
        )
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    ap.add_argument(
        "--offline", action="store_true", help="skip the variants that ask the model"
    )
    ap.add_argument(
        "--only", default="", help="run only the rows whose title has this word"
    )
    args = ap.parse_args()
    keep = ROOT / "runs/_abl_keep"
    shutil.rmtree(keep, ignore_errors=True)
    for src in KEEP:
        if src.exists():
            shutil.copytree(src, keep / src.name)
    done: list[dict[str, Any]] = []
    try:
        # Predict reads a FAST run: the rules-only one
        for title, kind, variants in ROWS:
            if args.only and args.only.lower() not in title.lower():
                continue
            results: list[tuple[str, dict[str, Any]]] = []
            for label, go, needs_model in variants:
                if needs_model and args.offline:
                    continue
                if "one channel" in title and not (ROOT / f"{ABL}/fast_rules").exists():
                    fast_variant("rules", False, {})()
                if kind == "predict" and not (ROOT / f"{ABL}/fast_rules").exists():
                    fast_variant("rules", False, {})()
                print(f"{title}: {label} ...", flush=True)
                try:
                    results.append((label, go()))
                except Exception as exc:  # one failed variant must not lose the others
                    results.append(
                        (
                            label,
                            {
                                "status": f"failed: {type(exc).__name__}: {str(exc)[:120]}"
                            },
                        )
                    )
            if results:
                done.append(
                    {
                        "title": title,
                        "variants": [{"label": a, **b} for a, b in results],
                    }
                )
                print(
                    table(
                        [
                            (a, b)
                            for a, b in results
                            if "records" in b or "channels" in b or "event_rows" in b
                        ]
                        or [("-", {"status": "all failed"})]
                    ),
                    flush=True,
                )
    finally:
        for src in KEEP:
            if (keep / src.name).exists():
                shutil.rmtree(src, ignore_errors=True)
                shutil.copytree(keep / src.name, src)
        shutil.rmtree(keep, ignore_errors=True)
        shutil.rmtree(ROOT / ABL, ignore_errors=True)
        shutil.rmtree(ROOT / ABL_DATA, ignore_errors=True)
    (ROOT / "research/ablation.json").write_text(
        json.dumps(done, indent=2) + "\n", encoding="utf-8"
    )
    md = [
        "# Each technique with and without it",
        "",
        "Written by `make ablate` (research/ablate.py). Dry runs on the committed data; a row that asks the model is one run on one seed.",
        "",
    ]
    for d in done:
        ok = [
            (v["label"], {k: x for k, x in v.items() if k != "label"})
            for v in d["variants"]
            if "records" in v or "channels" in v or "event_rows" in v
        ]
        md += [f"## {d['title']}", "", table(ok) if ok else "No variant finished.", ""]
        bad = [
            v for v in d["variants"] if str(v.get("status", "ok")).startswith("failed")
        ]
        md += [f"- {v['label']}: {v['status']}" for v in bad] + ([""] if bad else [])
    (ROOT / "research/ablation.md").write_text("\n".join(md), encoding="utf-8")
    print("written research/ablation.md and research/ablation.json")


if __name__ == "__main__":
    main()
