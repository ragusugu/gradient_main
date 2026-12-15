"""The pool of titles a channel may schedule, each with ONE theme of its own, and the themes the week is planned on.

A title can fit several themes (stage 3 scores it under each). For planning, every title belongs to exactly one theme, so the
theme mix of a week adds up to 100%:
  film      its best theme: the theme with the highest stage 3 score for it (a tie goes to the higher-ranked theme)
  episode   the theme of its series: the theme most of the series' usable episodes have as their best theme (a tie goes to
            the theme with the higher total score, then the higher rank), so a series is never split over several themes
`on_air_minutes` is how long a title is on air: a film is its length plus its breaks (in/break_rules.json, break_plan.py), an
episode is its length plus 6 ad minutes for every started hour.

The planned themes are chosen by the 20% rule: going down the trend ranking, a theme is planned only if its titles can fill at
least MIN_SHARE of the week's hours on air; a theme below that is skipped and the next one is tried, until `plan_themes` (in/schedule_settings.json) are found.
If too few are found, themes the agent removed at stage 2 (out/history.csv) are tried on the titles no planned theme holds, by the
same 20% test. What is still missing is an open slot: airtime left for others to fill.
Writes out/<channel>_schedule_pool_stage6.csv (the usable titles) and out/<channel>_plan_themes_stage6.json (the choice and why).

    python tests/code-test/schedule_pool.py [--channel FC01]
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from fastlib import calendar_themes
from fastlib.break_plan import load_rules, on_air_minutes, rule_for
from fastlib.channels import CHANNEL_HELP, pick
from fastlib.paths import setting_file
from fastlib.schedule_settings import load_settings
from fastlib.stages import stage_path
from fastlib.title_status import LAUNCH_OFFSET_DAYS, excluded

HERE = Path(__file__).parent
DATA = HERE.parent / "data" / "out"
PLAN_THEMES = 4
MIN_SHARE = 0.20
WEEK_HOURS = 168
AD_MINUTES_PER_HOUR = 6
COLUMNS = [
    "title_id", "title", "kind", "series_id", "episode_no", "year", "genre", "duration_min", "slot_minutes", "on_air_minutes", "theme",
    "theme_score", "other_themes_dropped", "in_plan", "rights_holder", "window",
]  # fmt: skip


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def air_time(kind: str, minutes: float, rule: dict) -> tuple[float, float]:
    """(slot, on air) minutes. Slot is the length plus 6 ad minutes per started hour; a film is on air with its breaks."""
    slot = minutes + AD_MINUTES_PER_HOUR * math.ceil(minutes / 60)
    return slot, (
        on_air_minutes(minutes, rule["segment_minutes"], rule["break_minutes"])
        if kind == "film"
        else slot
    )


def choose_plan(
    stage2: list[dict[str, str]],
    hours: dict[str, float],
    n: int = PLAN_THEMES,
    min_share: float = MIN_SHARE,
    week: float = WEEK_HOURS,
    live: set[str] | None = None,
) -> dict:
    """Walks the kept themes by trend rank: a theme with at least min_share of the week's hours is planned, one with less is skipped.

    A calendar theme (source other than trends) is considered only when it is in `live` (an event of the channel is near that week),
    and then it goes first."""
    accepted: list[dict] = []
    skipped: list[dict] = []
    for r in sorted(
        (
            r
            for r in stage2
            if r["final"] == "keep"
            and hours.get(r["theme"], 0) > 0
            and (r.get("source", "trends") == "trends" or r["theme"] in (live or set()))
        ),
        key=lambda r: (r.get("source", "trends") == "trends", int(r["rank"])),
    ):
        if len(accepted) == n:
            break
        share = hours[r["theme"]] / week
        entry = {
            "theme": r["theme"],
            "rank": int(r["rank"]),
            "on_air_hours": round(hours[r["theme"]], 1),
            "share_percent": round(100 * share, 1),
        }
        if share >= min_share:
            accepted.append(entry)
        else:
            skipped.append(
                entry
                | {
                    "reason": f"{100 * share:.0f}% of the week, below the {100 * min_share:.0f}% needed"
                }
            )
    return {
        "accepted": accepted,
        "skipped": skipped,
        "open_slot_percent": round(100 * min_share * (n - len(accepted)), 1),
    }


def build_pool(
    stage5: list[dict[str, str]],
    episode_no: dict[str, str],
    stage2: list[dict[str, str]],
    rule: dict | None = None,
    n: int = PLAN_THEMES,
    min_share: float = MIN_SHARE,
    live: set[str] | None = None,
) -> tuple[list[dict[str, str]], dict]:
    """The usable titles with one theme each, and the plan of themes (see choose_plan)."""
    rule = rule or rule_for(load_rules())
    rows = [r for r in stage5 if r["status"] == "cleared"]
    by_title: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in rows:
        by_title[r["title_id"]].append(r)
    best = {
        tid: next(
            (r for r in rs if r["best_theme"] == "yes"),
            max(rs, key=lambda r: (int(r["score"]), -int(r["theme_rank"]))),
        )
        for tid, rs in by_title.items()
    }
    series_votes: dict[str, dict[str, list[int]]] = defaultdict(
        lambda: defaultdict(lambda: [0, 0, 0])
    )
    for b in best.values():
        if b["kind"] != "film" and b["series_id"]:
            v = series_votes[b["series_id"]][b["theme"]]
            v[0] += 1
            v[1] += int(b["score"])
            v[2] = -int(b["theme_rank"])
    series_theme = {
        s: max(votes, key=lambda t: tuple(votes[t]))
        for s, votes in series_votes.items()
    }
    rank = {r["theme"]: int(r["theme_rank"]) for r in rows}
    out, hours = [], defaultdict(float)
    for tid, b in best.items():
        theme = (
            series_theme[b["series_id"]]
            if b["kind"] != "film" and b["series_id"] in series_theme
            else b["theme"]
        )
        r = next((x for x in by_title[tid] if x["theme"] == theme), b)
        slot, air = air_time(r["kind"], float(r["duration_min"]), rule)
        hours[theme] += air / 60
        out.append({
            "title_id": tid, "title": r["title"], "kind": r["kind"], "series_id": r["series_id"], "episode_no": episode_no.get(tid, ""), "year": r["year"],
            "genre": r["genre"], "duration_min": r["duration_min"], "slot_minutes": f"{slot:g}", "on_air_minutes": f"{air:g}", "theme": theme,
            "theme_score": r["score"] if r["theme"] == theme else "", "other_themes_dropped": str(len({x["theme"] for x in by_title[tid]}) - 1),
            "in_plan": "no", "rights_holder": r["rights_holder"], "window": r["window"],
        })  # fmt: skip
    plan = choose_plan(stage2, hours, n, min_share, live=live)
    chosen = {a["theme"] for a in plan["accepted"]}
    for row in out:
        row["in_plan"] = "yes" if row["theme"] in chosen else "no"
    out.sort(
        key=lambda r: (
            r["kind"] != "film",
            rank.get(r["theme"], 99),
            r["series_id"],
            int(r["episode_no"] or 0),
            r["title_id"],
        )
    )
    return out, plan


def rescue(
    plan: dict,
    pool: list[dict[str, str]],
    history: list[dict[str, str]],
    candidates: dict[str, dict],
    titles: list[dict[str, str]],
    usable: dict[str, dict[str, str]],
    rule: dict,
    n: int = PLAN_THEMES,
    min_share: float = MIN_SHARE,
) -> list[dict[str, str]]:
    """Tries the themes the agent removed at stage 2 (in out/history.csv), on usable titles no pool title already holds.

    `candidates` maps a theme to {archive_genres, story_words, people}; `usable` maps title_id to {title, episode_no, year,
    rights_holder, window, kind, series_id, ...} for the channel's cleared titles. A theme with at least `min_share` of the week is
    added to the plan and its titles to the pool; plan["rescued"] and plan["open_slot_percent"] are updated."""
    from fastlib.split_movies import match

    taken = {r["title_id"] for r in pool}
    added: list[dict[str, str]] = []
    plan.setdefault("rescued", [])
    removed = list(
        dict.fromkeys(
            h["theme"]
            for h in history
            if h["removed_at_stage"].endswith("agent") and h["theme"] in candidates
        )
    )
    for theme in removed:
        if len(plan["accepted"]) >= n:
            break
        found = []
        for t in titles:
            u = usable.get(t["title_id"])
            m = (
                match(candidates[theme], t)
                if u and t["title_id"] not in taken
                else None
            )
            if m and int(str(m["score"])) >= 3:
                found.append((t, u, m))
        air = [
            air_time(t["kind"], float(t["duration_min"]), rule)[1] / 60
            for t, _, _ in found
        ]
        share = sum(air) / WEEK_HOURS
        if found and share >= min_share:
            for t, u, m in found:
                slot, onair = air_time(t["kind"], float(t["duration_min"]), rule)
                added.append({
                    "title_id": t["title_id"], "title": u["title"], "kind": t["kind"], "series_id": t["series_id"], "episode_no": t["episode_no"], "year": t["year"],
                    "genre": t["genre"], "duration_min": t["duration_min"], "slot_minutes": f"{slot:g}", "on_air_minutes": f"{onair:g}", "theme": theme,
                    "theme_score": str(m["score"]), "other_themes_dropped": "0", "in_plan": "yes", "rights_holder": u["rights_holder"], "window": u["window"],
                })  # fmt: skip
                taken.add(t["title_id"])
            entry = {
                "theme": theme,
                "rank": 0,
                "on_air_hours": round(sum(air), 1),
                "share_percent": round(100 * share, 1),
                "source": "removed by the agent at stage 2, found again in history.csv",
            }
            plan["accepted"].append(entry)
            plan["rescued"].append(entry)
        else:
            plan.setdefault("not_rescued", []).append(
                {
                    "theme": theme,
                    "titles": len(found),
                    "share_percent": round(100 * share, 1),
                }
            )
    plan["open_slot_percent"] = round(100 * min_share * (n - len(plan["accepted"])), 1)
    return added


def main(
    channel: str, src: Path = DATA / "in", out: Path = DATA / "output"
) -> tuple[list[dict[str, str]], dict]:
    stage5 = read(stage_path(out, f"{channel}_theme_movies_stage5.csv"))
    stage2 = read(stage_path(out, "theme_filter_stage2.csv"))
    regional = read(src / "titles_regional.csv")
    rule = rule_for(load_rules(setting_file(src, "break_rules.json")))
    settings = load_settings(setting_file(src, "schedule_settings.json"))
    n, min_share = (
        int(settings["plan_themes"]),
        settings["min_theme_share_percent"] / 100,
    )
    as_of = date.fromisoformat(
        json.loads((src / "meta.json").read_text(encoding="utf-8"))["as_of_date"]
    )
    first_day = as_of + timedelta(days=LAUNCH_OFFSET_DAYS)
    ch_row = next(
        c for c in read(src / "channel/channels.csv") if c["channel_id"] == channel
    )
    live = calendar_themes.live_kinds(
        calendar_themes.read(calendar_themes.EVENTS),
        ch_row,
        first_day,
        first_day + timedelta(days=6),
        int(settings["event_lead_days"]),
    )
    calendar_kinds = {
        r["theme"] for r in stage2 if r.get("source", "trends") != "trends"
    }
    # a calendar theme that is not live this week must not take titles from the trend themes
    stage5 = [
        r for r in stage5 if r["theme"] not in calendar_kinds or r["theme"] in live
    ]
    status = stage_path(out, f"{channel}_title_status_stage6.csv")
    if status.exists():  # titles resting or retired for poor performance are left out
        skip = excluded(read(status), first_day)
        stage5 = [
            r
            for r in stage5
            if r["title_id"] not in skip and r["series_id"] not in skip
        ]
    rows, plan = build_pool(
        stage5,
        {t["title_id"]: t["episode_no"] for t in regional},
        stage2,
        rule,
        n,
        min_share,
        live,
    )
    if len(plan["accepted"]) < n and (stage_path(out, "history.csv")).exists():
        from fastlib.channel_rules import eligible
        from fastlib.contract_tool import ContractTool

        ch = next(
            c for c in read(src / "channel/channels.csv") if c["channel_id"] == channel
        )
        tool = ContractTool(src / "rights")
        names = {t["title_id"]: t for t in regional}
        usable = {}
        for t in regional:
            if eligible(ch, t):
                v = tool.check(t["title_id"], ch)
                if v["status"] == "cleared":
                    usable[t["title_id"]] = {
                        "title": t["title"],
                        "rights_holder": v["rights_holder"],
                        "window": v["window"],
                    }
        mapping = {
            m["theme"]: m for m in read(calendar_themes.TREND / "theme_mapping.csv")
        }
        stage1 = {
            r["theme"]: r for r in read(stage_path(out, "theme_filter_stage1.csv"))
        }
        candidates = {
            th: {
                "archive_genres": m["archive_genres"],
                "story_words": m["story_words"],
                "people": stage1.get(th, {}).get("people", ""),
            }
            for th, m in mapping.items()
        }
        catalogue = [t for t in read(src / "titles.csv") if t["title_id"] in names]
        rows += rescue(
            plan,
            rows,
            read(stage_path(out, "history.csv")),
            candidates,
            [t | {"episode_no": names[t["title_id"]]["episode_no"]} for t in catalogue],
            usable,
            rule,
            n,
            min_share,
        )
    plan |= {
        "channel": channel,
        "week_hours": WEEK_HOURS,
        "min_share_percent": 100 * min_share,
        "themes_wanted": n,
        "break_rule": rule,
    }
    with (stage_path(out, f"{channel}_schedule_pool_stage6.csv")).open(
        "w", encoding="utf-8", newline=""
    ) as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    (stage_path(out, f"{channel}_plan_themes_stage6.json")).write_text(
        json.dumps(plan, indent=2) + "\n", encoding="utf-8"
    )
    return rows, plan


def report(cid: str, pool: list[dict[str, str]], plan: dict) -> None:
    print(
        f"{cid}: {len(pool)} usable titles ({sum(r['kind'] == 'film' for r in pool)} films, {sum(r['kind'] != 'film' for r in pool)} episodes), break rule {plan['break_rule']['name']}"
    )
    for e in plan["accepted"]:
        print(
            f"  PLANNED  {e['theme']:14} {e['on_air_hours']:6.1f} h on air = {e['share_percent']:4.1f}% of the week"
        )
    for e in plan["skipped"]:
        print(
            f"  skipped  {e['theme']:14} {e['on_air_hours']:6.1f} h on air = {e['share_percent']:4.1f}%  {e['reason']}"
        )
    print(f"  open slot: {plan['open_slot_percent']}% of the week")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    ap.add_argument("--channel", nargs="+", help=CHANNEL_HELP)
    for cid in pick(ap.parse_args().channel):
        report(cid, *main(cid))
