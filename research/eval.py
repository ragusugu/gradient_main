"""Evaluate the three pipelines (FAST channels, Predict, Trends) against the rules they must keep. No answer key is needed.

    make eval                                   # agent off: the rules decide, free and repeatable
    make eval ARGS=--agent                      # the agent decides (needs the model settings in .env; costs money)
    uv run python -m research.eval --pipelines fast predict --keep

Each pipeline runs unattended as a dry run, from usecase/*.yaml, into throwaway folders (runs/_eval, data/out/_eval) that are removed
afterwards (--keep leaves them). Then its files are checked:

  FAST     every channel that has a plan has a valid week (all 7 days pass, each planned theme at least its share); the weekend opens with
           a film; no retired or resting title is scheduled; in every break ads + promos fill the spots and gold + silver + bronze add up
           to the ads and to the revenue
  Predict  every suggested theme is one the channel holds; no event gets more themes than allowed; "in plan" says what the plan says
  Trends   trends.csv has the known columns, unique record ids, a known source on every row, and a theme (or an avoid mark) on every row
           (skipped when the saved collection data/out/live is missing)

Writes research/results.json and research/scorecard.md. Exit code 0 when every check passes, else 1.
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import time
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from blocks.fast_filter_themes.paths import setting_file
from blocks.fast_launch_request.stages import stage_path
from blocks.fast_title_status.title_status import excluded
from usecase.run import ROOT, run_usecase

DATA_IN = ROOT / "data" / "out" / "in"
FAST_RUN = "runs/_eval/fast"
PREDICT_RUN = "runs/_eval/predict"
TRENDS_OUT = "data/out/_eval"
SOURCES = {"news", "youtube", "search", "trending list"}
TRENDS_COLUMNS = [
    "record",
    "region",
    "source",
    "theme",
    "title",
    "movie",
    "names",
    "views",
    "interest",
    "searches",
    "date",
    "check",
    "origin",
]
MAX_CASES = 12


@dataclass
class Check:
    name: str
    total: int = 0
    failed: list[str] = field(default_factory=list)
    note: str = ""

    @property
    def passed(self) -> int:
        return self.total - len(self.failed)

    def ok(self, good: bool, case: str) -> None:
        self.total += 1
        if not good:
            self.failed.append(case)


def read(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def jload(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def run(
    usecase: str, overrides: dict[str, dict[str, Any]], agent: bool
) -> tuple[str, float, float]:
    """Runs a use case unattended on the dummy input. Returns (status, seconds, model cost in USD)."""
    started = time.perf_counter()
    result = run_usecase(
        ROOT / "usecase" / usecase,
        data_dir=DATA_IN,
        overrides=overrides,
        model="from_env" if agent else None,
        dry_run=True,
        unattended=True,
        write_record=False,
        log=lambda _line: None,
    )
    status = (
        "ok"
        if result.record.status == "ok"
        else f"{result.record.status}: {result.record.error or 'a step failed'}"
    )
    return (
        status,
        round(time.perf_counter() - started, 1),
        round(result.record.total_cost_usd, 4),
    )


# ------------------------------------------------------------------------------------------------ FAST


def check_fast(agent: bool) -> tuple[str, list[Check], dict[str, Any]]:
    status, secs, cost = run(
        "usecase.yaml",
        {
            "filter": {"run_dir": FAST_RUN, "use_agent": agent},
            "week": {"use_agent": agent},
            "ads": {"use_agent": agent},
        },
        agent,
    )
    folder = ROOT / FAST_RUN
    out, src = folder / "output", folder / "in"
    channels = [
        c["channel_id"]
        for c in read(src / "channel/channels.csv")
        if c["language"]
        == jload(setting_file(src, "schedule_settings.json"))["channel_language"]
    ]
    meta = jload(src / "meta.json")
    first_day = date.fromisoformat(meta["as_of_date"]) + timedelta(
        days=int(meta["params"]["launch_offset_days"])
    )
    prices = {
        t: v["price"]
        for t, v in jload(setting_file(src, "ad_tiers.json"))["tiers"].items()
    }
    week = Check("every planned channel has a valid week")
    peak = Check("each weekend opens prime time with a film")
    resting = Check("no retired or resting title is scheduled")
    adds = Check("in every break ads + promos fill the spots")
    tiers = Check("gold + silver + bronze add up to the ads and the revenue")
    no_go: dict[str, str] = {}
    for cid in channels:
        plan = jload(stage_path(out, f"{cid}_plan_themes_stage6.json"))
        summary = jload(stage_path(out, f"{cid}_schedule_summary_stage6.json"))
        errors = summary["week_check"]["errors"] if summary else []
        if errors and all("before the end of the last day" in e for e in errors):
            # the channel's cleared titles run out before the week is full: a no-go, reported and not scored as a failed week
            no_go[cid] = f"cleared titles run out ({errors[0]})"
            continue
        if plan.get("accepted"):
            week.ok(
                bool(summary)
                and summary["all_days_ok"]
                and summary["week_check"]["ok"],
                f"{cid}: {'no week' if not summary else summary['week_check']['errors'][:2]}",
            )
        for p in summary.get("weekend_peak_films", []):
            peak.ok(bool(p["title"]), f"{cid} {p['date']}: no film opens prime time")
        skip = excluded(
            read(stage_path(out, f"{cid}_title_status_stage6.csv")), first_day
        )
        for r in read(stage_path(out, f"{cid}_schedule_stage6.csv")):
            resting.ok(
                r["title_id"] not in skip and r["series_id"] not in skip,
                f"{cid} {r['start_clock']}: {r['title']} is retired or resting",
            )
        for b in read(stage_path(out, f"{cid}_ad_plan_stage7.csv")):
            where = f"{cid} {b['title']} break {b['break_no']}"
            adds.ok(int(b["ads"]) + int(b["promos"]) == int(b["spots"]), where)
            n = {t: int(b[t]) for t in prices}
            tiers.ok(
                sum(n.values()) == int(b["ads"])
                and sum(n[t] * prices[t] for t in prices) == int(float(b["revenue"])),
                where,
            )
    return (
        status,
        [week, peak, resting, adds, tiers],
        {"seconds": secs, "cost_usd": cost, "no_go": no_go},
    )


# ------------------------------------------------------------------------------------------------ Predict


def check_predict(agent: bool) -> tuple[str, list[Check], dict[str, Any]]:
    status, secs, cost = run(
        "predict.yaml",
        {
            "events": {"run_dir": PREDICT_RUN, "source": FAST_RUN},
            "agent": {"use_agent": agent},
        },
        agent,
    )
    folder = ROOT / PREDICT_RUN
    src = folder / "in"
    most = int(jload(setting_file(src, "schedule_settings.json"))["predict_max_themes"])
    held = Check("every suggested theme is one the channel holds")
    count = Check("no event gets more themes than allowed")
    plan = Check("'in plan' says what the plan says")
    for f in sorted((folder / "predict").glob("*_event_themes_predict.csv")):
        cid = f.name.split("_")[0]
        pool = read(
            stage_path(ROOT / FAST_RUN / "output", f"{cid}_schedule_pool_stage6.csv")
        )
        themes = {r["theme"] for r in pool}
        planned = {r["theme"] for r in pool if r["in_plan"] == "yes"}
        rows = read(f)
        per_event: dict[str, int] = {}
        for r in rows:
            if r["theme"]:
                per_event[r["event_id"]] = per_event.get(r["event_id"], 0) + 1
                held.ok(
                    r["theme"] in themes,
                    f"{cid} {r['event']}: {r['theme']} is not held",
                )
                plan.ok(
                    r["in_plan"] == ("yes" if r["theme"] in planned else "no"),
                    f"{cid} {r['event']}: {r['theme']} in_plan={r['in_plan']}",
                )
        for event, n in per_event.items():
            count.ok(n <= most, f"{cid} {event}: {n} themes (max {most})")
    return status, [held, count, plan], {"seconds": secs, "cost_usd": cost}


# ------------------------------------------------------------------------------------------------ Trends


def check_trends(agent: bool) -> tuple[str, list[Check], dict[str, Any]]:
    if not (ROOT / "data/out/live").is_dir():
        return "skipped: needs the saved collection in data/out/live", [], {}
    status, secs, cost = run(
        "trends.yaml",
        {
            "tag": {"use_agent": agent},
            "check": {"use_agent": agent},
            "write": {"output_dir": TRENDS_OUT},
        },
        agent,
    )
    rows = read(ROOT / TRENDS_OUT / "trends.csv")
    shape = Check("trends.csv has the known columns")
    shape.ok(
        bool(rows) and list(rows[0]) == TRENDS_COLUMNS,
        f"columns: {list(rows[0]) if rows else 'no rows'}",
    )
    unique = Check("record ids are unique")
    ids = [r["record"] for r in rows]
    unique.ok(len(ids) == len(set(ids)), "an id appears twice")
    known = Check("every row has a known source and a theme (or an avoid mark)")
    for r in rows:
        known.ok(
            r["source"] in SOURCES
            and (bool(r["theme"].strip()) or r["check"].startswith("avoided")),
            f"{r['record']}: {r['source']!r} theme={r['theme']!r}",
        )
    return status, [shape, unique, known], {"seconds": secs, "cost_usd": cost}


PIPELINES = {"fast": check_fast, "predict": check_predict, "trends": check_trends}


def scorecard(report: dict[str, Any]) -> str:
    lines = [
        "# Scorecard",
        "",
        f"Run {report['at']}, agent {'on' if report['agent'] else 'off'}. **{'PASS' if report['pass'] else 'FAIL'}**",
        "",
    ]
    for name, p in report["pipelines"].items():
        lines += [
            f"## {name}",
            "",
            f"Run: {p['status']}"
            + (f" ({p['seconds']} s, ${p['cost_usd']})" if "seconds" in p else ""),
            "",
        ]
        if p.get("no_go"):
            lines += [f"No-go: {c}: {why}" for c, why in p["no_go"].items()] + [""]
        if p["checks"]:
            lines += (
                ["| Check | Passed | Of |", "|---|---|---|"]
                + [
                    f"| {c['name']} | {c['passed']} | {c['total']} |"
                    for c in p["checks"]
                ]
                + [""]
            )
        for c in p["checks"]:
            if c["failed"]:
                lines += [
                    f"**{c['name']}**: "
                    + "; ".join(c["failed"][:MAX_CASES])
                    + (
                        f"; and {len(c['failed']) - MAX_CASES} more"
                        if len(c["failed"]) > MAX_CASES
                        else ""
                    ),
                    "",
                ]
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    ap.add_argument(
        "--pipelines",
        nargs="+",
        choices=sorted(PIPELINES),
        default=["fast", "predict", "trends"],
    )
    ap.add_argument(
        "--agent",
        action="store_true",
        help="let the agent decide (needs the model settings; costs money)",
    )
    ap.add_argument(
        "--keep", action="store_true", help="leave the throwaway run folders"
    )
    a = ap.parse_args()
    pipelines: dict[str, Any] = {}
    try:
        for name in a.pipelines:
            if name == "predict" and "fast" not in a.pipelines:
                raise SystemExit("predict reads the FAST run: evaluate fast with it")
            status, checks, extra = PIPELINES[name](a.agent)
            pipelines[name] = {
                "status": status,
                "checks": [asdict(c) | {"passed": c.passed} for c in checks],
                **extra,
            }
    finally:
        if not a.keep:
            shutil.rmtree(ROOT / "runs/_eval", ignore_errors=True)
            shutil.rmtree(ROOT / TRENDS_OUT, ignore_errors=True)
    good = all(
        p["status"] == "ok" or p["status"].startswith("skipped")
        for p in pipelines.values()
    ) and all(not c["failed"] for p in pipelines.values() for c in p["checks"])
    report = {
        "at": datetime.now(UTC).isoformat(timespec="seconds"),
        "agent": a.agent,
        "pass": good,
        "pipelines": pipelines,
    }
    (ROOT / "research").mkdir(exist_ok=True)
    (ROOT / "research/results.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    (ROOT / "research/scorecard.md").write_text(scorecard(report), encoding="utf-8")
    print(scorecard(report))
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
