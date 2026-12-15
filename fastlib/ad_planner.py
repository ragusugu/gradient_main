"""Stage 7: how many ad spots of each break (films and episodes) carry ads, and how many carry promos.

The agent (prompts/ad_planner_agent.md) gets one day's films at a time and answers three numbers for each: ads in the first break, in the
middle breaks and in the last break. Code checks them against the cap (expected sold spots rounded up + `extra_over_expected`, from
in/ad_demand.json). A film the agent skips or gets wrong, or every film when there is no model, gets the rule-based mix.
An episode block has one break after each episode (its ad minutes, 6 for each started hour, shared out).

Reads out/<channel>_schedule_stage6.csv and out/<channel>_schedule_breaks_stage6.csv. Writes
  out/<channel>_ad_plan_stage7.csv           one row for each break: spots, ads, promos, who decided
  out/<channel>_ad_summary_stage7.json       totals

    python tests/code-test/ad_planner.py [--channel FC01] [--no-agent]
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

from pydantic import BaseModel

from contract.agent import Agent  # noqa: E402
from contract.model import Model  # noqa: E402
from fastlib.channels import CHANNEL_HELP, pick  # noqa: E402
from fastlib.paths import setting_file
from fastlib.prompt_loader import fill_prompt, load_prompt  # noqa: E402
from fastlib.stages import stage_path
from fastlib.theme_filter import load_env  # noqa: E402
from usecase.model_adapters import make_model  # noqa: E402

HERE = Path(__file__).parent
DATA = HERE.parent / "data" / "out"
COLUMNS = [
    "date", "title_id", "title", "kind", "theme", "daypart", "break_no", "start_clock",
    "spots", "ads", "promos", "gold", "silver", "bronze", "revenue", "source", "mix_source",
]  # fmt: skip


class FilmAds(BaseModel):
    id: str
    first: int
    middle: int
    last: int
    gold: float = -1
    silver: float = -1
    bronze: float = -1
    why: str = ""


class AdAnswer(BaseModel):
    films: list[FilmAds]


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def cap(spots: int, fill: float, extra: int) -> int:
    """Most ads one break may carry."""
    return min(spots, math.ceil(spots * fill) + extra)


def rule_mix(spots: int, fill: float, extra: int) -> tuple[int, int, int]:
    """(first, middle, last): more ads up front, promos at the end."""
    sold = round(spots * fill)
    top = cap(spots, fill, extra)
    return min(top, sold + 1), min(top, sold), min(top, round(sold / 2))


def floor_of(spots: int, fill: float, share: float, peak: bool) -> int:
    """Fewest ads for the first and the middle breaks of a peak airing: `share` of the expected sold spots, rounded down."""
    return math.floor(spots * fill * share) if peak else 0


def mix_errors(f: FilmAds, low: int, limit: int) -> list[str]:
    """The ad counts that break the cap, or the floor (first and middle breaks only; the last break may be mostly promos)."""
    return [
        f"{f.id}: {name}={v} is outside {lo}..{limit}"
        for name, v, lo in (
            ("first", f.first, low),
            ("middle", f.middle, low),
            ("last", f.last, 0),
        )
        if not lo <= v <= limit
    ]


TIERS = ("gold", "silver", "bronze")


def target_mix(daypart: str, tiers: dict) -> dict[str, float]:
    """The tier shares asked for by the plan: the peak mix in a peak daypart, else the off-peak mix."""
    return (
        tiers["peak_mix"] if daypart in tiers["peak_dayparts"] else tiers["offpeak_mix"]
    )


def mix_ok(f: FilmAds, target: dict[str, float], tolerance: float) -> bool:
    """The agent's tier shares add up to 1 and each is within `tolerance` of the target."""
    got = {t: getattr(f, t) for t in TIERS}
    return abs(sum(got.values()) - 1) < 0.01 and all(
        abs(got[t] - target[t]) <= tolerance + 1e-9 for t in TIERS
    )


def split_ads(ads: int, mix: dict[str, float]) -> dict[str, int]:
    """`ads` spots shared among the tiers by `mix`, whole spots, largest remainder first, so the parts add up to `ads`."""
    raw = {t: ads * mix[t] for t in TIERS}
    out = {t: int(raw[t]) for t in TIERS}
    for t in sorted(TIERS, key=lambda t: raw[t] - out[t], reverse=True)[
        : ads - sum(out.values())
    ]:
        out[t] += 1
    return out


def films_of_day(schedule: list[dict], breaks: list[dict]) -> dict[str, list[dict]]:
    """date -> films with their breaks (a break belongs to the film row of its title that holds its start)."""
    by_day: dict[str, list[dict]] = defaultdict(list)
    for r in schedule:
        if r["kind"] not in ("film", "episode"):
            continue
        mine = [
            b
            for b in breaks
            if b["title_id"] == r["title_id"]
            and float(r["start"]) <= float(b["start"]) < float(r["end"])
        ]
        if mine:
            by_day[r["date"]].append(
                {**r, "id": f"{r['title_id']}@{r['start']}", "breaks": mine}
            )
    return by_day


def ask_agent(
    model: Model, prompt: str, films: list[dict], demand: dict, tiers: dict, date: str
) -> dict[str, FilmAds]:
    lines = []
    for f in films:
        spots = int(f["breaks"][0]["ad_spots"])
        fill = demand["fill_rate"][f["daypart"]]
        lines.append(
            {
                "id": f["id"], "title": f["title"], "kind": f["kind"], "daypart": f["daypart"],
                "breaks": len(f["breaks"]), "spots": spots, "fill_rate": fill,
                "cap": cap(spots, fill, demand["extra_over_expected"]),
                "floor": floor_of(spots, fill, demand["min_share_of_expected"], f["daypart"] in tiers["peak_dayparts"]),
                "target_mix": target_mix(f["daypart"], tiers), "tolerance": tiers["tolerance"],
            }
        )  # fmt: skip
    agent = Agent(
        model,
        system=prompt,
        tools=[],
        answer_model=AdAnswer,
        max_steps=3,
        max_tokens=4000,
    )
    run = agent.run(f"Airings on {date}:\n{json.dumps(lines)}")
    if run.answer is None:
        return {}
    by_id = {x["id"]: x for x in lines}
    return {
        f.id: f
        for f in run.answer.films
        if f.id in by_id and not mix_errors(f, by_id[f.id]["floor"], by_id[f.id]["cap"])
    }


def plan(
    schedule: list[dict],
    breaks: list[dict],
    demand: dict,
    tiers: dict,
    model: Model | None,
    prompt: str = "",
) -> list[dict]:
    rows = []
    extra = demand["extra_over_expected"]
    for date, films in films_of_day(schedule, breaks).items():
        asked = ask_agent(model, prompt, films, demand, tiers, date) if model else {}
        for f in films:
            fill = demand["fill_rate"][f["daypart"]]
            bs = f["breaks"]
            spots = int(bs[0]["ad_spots"])
            got = asked.get(f["id"])
            first, middle, last = (
                (got.first, got.middle, got.last)
                if got
                else rule_mix(spots, fill, extra)
            )
            if not got:
                low = floor_of(
                    spots,
                    fill,
                    demand["min_share_of_expected"],
                    f["daypart"] in tiers["peak_dayparts"],
                )
                first, middle = max(first, low), max(middle, low)
            for i, b in enumerate(bs):
                ads = first if i == 0 else last if i == len(bs) - 1 else middle
                ads = min(ads, int(b["ad_spots"]))
                target = target_mix(b["daypart"], tiers)
                # the agent's shares count only where they are close to the target of this break's own daypart
                own_mix = (
                    {t: getattr(got, t) for t in TIERS}
                    if got and mix_ok(got, target, tiers["tolerance"])
                    else None
                )
                n = split_ads(ads, own_mix or target)
                rows.append(
                    {
                        "date": date, "title_id": f["title_id"], "title": f["title"], "kind": f["kind"], "theme": f["theme"],
                        "daypart": b["daypart"], "break_no": b["break_no"], "start_clock": b["start_clock"],
                        "spots": b["ad_spots"], "ads": ads, "promos": int(b["ad_spots"]) - ads, **n,
                        "revenue": sum(n[t] * tiers["tiers"][t]["price"] for t in TIERS),
                        "source": "agent" if got else "rule",
                        "mix_source": "agent" if own_mix else "plan",
                    }
                )  # fmt: skip
    return rows


def main(
    channel: str,
    use_agent: bool = True,
    model: Model | None = None,
    src: Path = DATA / "in",
    out: Path = DATA / "output",
    template: str | None = None,
) -> dict:
    schedule = read(stage_path(out, f"{channel}_schedule_stage6.csv"))
    breaks = read(stage_path(out, f"{channel}_schedule_breaks_stage6.csv"))
    demand = json.loads(
        (setting_file(src, "ad_demand.json")).read_text(encoding="utf-8")
    )
    tiers = json.loads((setting_file(src, "ad_tiers.json")).read_text(encoding="utf-8"))
    if use_agent and model is None:
        model = make_model(load_env(HERE.parent / ".env"))
    model = model if use_agent else None
    prompt = (
        (
            fill_prompt(template, "ad_planner_agent")
            if template
            else load_prompt("ad_planner_agent")
        )
        if model
        else ""
    )
    rows = plan(schedule, breaks, demand, tiers, model, prompt)
    with (stage_path(out, f"{channel}_ad_plan_stage7.csv")).open(
        "w", encoding="utf-8", newline=""
    ) as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    by_theme: dict[str, int] = defaultdict(int)
    by_daypart: dict[str, dict[str, int]] = defaultdict(
        lambda: dict.fromkeys(("ads", *TIERS, "revenue"), 0)
    )
    for r in rows:
        by_theme[r["theme"]] += r["ads"]
        for k in ("ads", *TIERS, "revenue"):
            by_daypart[r["daypart"]][k] += r[k]
    doc = {
        "breaks": len(rows),
        "spots": sum(int(r["spots"]) for r in rows),
        "ads": sum(r["ads"] for r in rows),
        "promos": sum(r["promos"] for r in rows),
        "tiers": {t: sum(r[t] for r in rows) for t in TIERS},
        "revenue_usd_dummy": sum(r["revenue"] for r in rows),
        "by_daypart": by_daypart,
        "ads_by_theme": dict(by_theme),
        "breaks_by_agent": sum(r["source"] == "agent" for r in rows),
        "mix_by_agent": sum(r["mix_source"] == "agent" for r in rows),
        "model_cost_usd": round(sum(c.cost_usd for c in model.calls), 4) if model else 0.0,
    }  # fmt: skip
    (stage_path(out, f"{channel}_ad_summary_stage7.json")).write_text(
        json.dumps(doc, indent=2) + "\n", encoding="utf-8"
    )
    return doc


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    ap.add_argument("--channel", nargs="+", help=CHANNEL_HELP)
    ap.add_argument("--no-agent", action="store_true")
    a = ap.parse_args()
    for cid in pick(a.channel):
        print(cid, json.dumps(main(cid, not a.no_agent), indent=2))
