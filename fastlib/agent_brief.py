"""The brief the scheduling agent reads: what the files in out/ mean, the week, the themes and the rules.

It is built from the files, so its numbers are always the ones in them, and saved as out/<channel>_agent_brief_stage6.md so a
person can read exactly what the agent is told. The instructions that go with it are in prompts/schedule_day_agent.md; build_prompt()
joins the two. The agent does not read the CSV files whole; it gets this brief and looks titles up with tools.

    python tests/code-test/agent_brief.py [--channel FC01]
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from fastlib.break_plan import ad_spots, break_marks, load_rules, on_air_minutes
from fastlib.channels import CHANNEL_HELP, pick
from fastlib.paths import setting_file
from fastlib.prompt_loader import fill_prompt, load_prompt
from fastlib.schedule_settings import load_settings
from fastlib.stages import stage_path

HERE = Path(__file__).parent
DATA = HERE.parent / "data" / "out"
LAUNCH_OFFSET_DAYS = 7  # the launch week starts this many days after as_of_date (the pipeline's launch_offset_days)


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def break_section(rules: dict, films: list[float]) -> list[str]:
    """The break rules with the on-air time of the shortest, an average and the longest planned film worked out."""
    sample = [min(films), sum(films) / len(films), max(films)] if films else [120.0]
    spot = rules["ad"]["spot_seconds"]
    lines = [
        "## Breaks inside a film",
        "A film is shown in pieces with a break between them and none after the last piece: `segment_minutes` of film, then a break of "
        "`break_minutes`, and again. A film of d minutes has ceil(d / segment) - 1 breaks, at film minutes segment, 2 x segment and so on, "
        f"and is on air for the film plus its breaks. Ad spots last {spot} seconds, so a break holds break_minutes x 60 / {spot} of them.",
        f"The rule in use is `{rules['default']}`"
        + (
            f", except {', '.join(f'{d}: `{r}`' for d, r in rules['by_daypart'].items())}"
            if rules["by_daypart"]
            else ""
        )
        + ". The rules can be changed in in/break_rules.json.",
        "",
        "| Rule | Segment | Break | Spots per break | "
        + " | ".join(f"On air for a {m:.0f} min film" for m in sample)
        + " |",
        "|---|---|---|---|" + "---|" * len(sample),
    ]
    for name, r in rules["rules"].items():
        seg, brk = r["segment_minutes"], r["break_minutes"]
        cells = " | ".join(
            f"{on_air_minutes(m, seg, brk):.0f} min ({len(break_marks(m, seg))} breaks)"
            for m in sample
        )
        lines.append(
            f"| {name} | {seg:g} min | {brk:g} min | {ad_spots(brk, spot)} | {cells} |"
        )
    lines.append("")
    return lines


def build_brief(
    channel: str, src: Path = DATA / "in", out: Path = DATA / "output"
) -> str:
    ch = next(
        c for c in read(src / "channel/channels.csv") if c["channel_id"] == channel
    )
    pool = read(stage_path(out, f"{channel}_schedule_pool_stage6.csv"))
    record = read(stage_path(out, f"{channel}_film_track_record_stage6.csv"))
    slots = json.loads(
        (stage_path(out, f"{channel}_time_slots_stage4.json")).read_text(
            encoding="utf-8"
        )
    )
    plan = json.loads(
        (stage_path(out, f"{channel}_plan_themes_stage6.json")).read_text(
            encoding="utf-8"
        )
    )
    themes = {r["theme"]: r for r in read(stage_path(out, "theme_filter_stage2.csv"))}
    rules = load_rules(setting_file(src, "break_rules.json"))
    settings = load_settings(setting_file(src, "schedule_settings.json"))
    recent = settings["recent_days"]
    as_of = date.fromisoformat(
        json.loads((src / "meta.json").read_text(encoding="utf-8"))["as_of_date"]
    )
    first = as_of + timedelta(days=LAUNCH_OFFSET_DAYS)
    days = [first + timedelta(days=i) for i in range(7)]
    weekend = [d for d in days if d.weekday() >= 5]
    by_theme: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in pool:
        by_theme[r["theme"]].append(r)
    planned = [a["theme"] for a in plan["accepted"]]
    week = plan["week_hours"]

    def hours(rs: list[dict[str, str]]) -> float:
        return sum(float(r["on_air_minutes"]) for r in rs) / 60

    def rank(t: str) -> str:
        return themes[t]["rank"] if t in themes else "-"

    lines = [
        f"# Brief for the scheduling agent: {ch['name']} ({channel})",
        "",
        f"Channel: {ch['language_name']}, state {ch['state']}, age group {ch['age_group']}, genres {ch['genres'].replace('|', ', ')}.",
        f"{ch['description']}",
        "",
        f"## The week to schedule: {days[0].isoformat()} ({days[0].strftime('%A')}) to {days[-1].isoformat()} ({days[-1].strftime('%A')})",
        f"One continuous run from 00:00 on the first day to 24:00 on the last day, {week} hours, no gaps and no overlaps. "
        f"Weekend days: {', '.join(d.strftime('%Y-%m-%d (%A)') for d in weekend)}.",
        "",
        "## Themes: every title has exactly ONE theme of its own",
        "A title can fit several trend themes. For planning it belongs to one only, so the theme mix adds up to 100%:",
        "- a film has its best theme (the highest stage 3 score, ties to the higher-ranked theme);",
        "- an episode has the theme of its series (the theme most of the series' episodes score best in), so a series is never split.",
        f"Hours are hours on air. A theme is planned only if its titles can fill at least {plan['min_share_percent']:.0f}% of the week "
        f"({plan['min_share_percent'] / 100 * week:.1f} hours); a theme below that is skipped and the next ranked one is tried.",
        "Schedule only the planned themes (`in_plan` = yes), best trend rank first, and mix them inside every day. "
        f"Give each planned theme at least {plan['min_share_percent']:.0f}% of the week's airtime.",
        "",
        "| Theme | In plan | Trend rank | Films | Episodes | Hours on air | Share of the week | What it is |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for t, rs in sorted(
        by_theme.items(), key=lambda kv: int(rank(kv[0]) if rank(kv[0]) != "-" else 99)
    ):
        lines.append(
            f"| {t} | {rs[0]['in_plan']} | {rank(t)} | {sum(r['kind'] == 'film' for r in rs)} | {sum(r['kind'] != 'film' for r in rs)} | {hours(rs):.1f} | "
            f"{100 * hours(rs) / week:.0f}% | {themes[t]['description'] if t in themes else ''} |"
        )
    plan_rows = [r for r in pool if r["in_plan"] == "yes"]
    lines += [
        "",
        f"The planned themes ({', '.join(planned)}) hold {len(plan_rows)} titles, {hours(plan_rows):.1f} hours on air; the week has {week} hours.",
    ]
    for s in plan["skipped"]:
        lines.append(f"Skipped: {s['theme']} (rank {s['rank']}), {s['reason']}.")
    for r in plan.get("rescued", []):
        lines.append(
            f"Rescued from history.csv: {r['theme']}, {r['share_percent']}% of the week."
        )
    lines.append(
        f"Open slot: {plan['open_slot_percent']:.0f}% of the week"
        + (
            " (airtime no theme could fill; leave it open for others to fill)."
            if plan["open_slot_percent"]
            else "."
        )
    )
    lines += [""] + break_section(
        rules, [float(r["duration_min"]) for r in plan_rows if r["kind"] == "film"]
    )
    lines += [
        "## When people watch (from the time-slot file, stage 4)",
        "Hours of viewing by daypart, share of the channel's total. Put films where films peak and episodes where episodes peak.",
        "",
        "| Daypart | Films | Episodes |",
        "|---|---|---|",
    ]
    share = {
        k: {r["slot"]: r["share_percent"] for r in slots[k]["all"]["ranking"]}
        for k in ("movies", "episodes")
    }
    for s in slots["slots"]:
        lines.append(
            f"| {s['name']} ({s['from']:02d}:00 to {s['to']:02d}:00) | {share['movies'].get(s['name'], 0)}% | {share['episodes'].get(s['name'], 0)}% |"
        )
    lines += [
        f"Best daypart: films {slots['movies']['all']['best_slot']} (weekdays {slots['movies']['weekday']['best_slot']}, weekends {slots['movies']['weekend']['best_slot']}); "
        f"episodes {slots['episodes']['all']['best_slot']} (weekdays {slots['episodes']['weekday']['best_slot']}, weekends {slots['episodes']['weekend']['best_slot']}).",
        "",
        "## Rules",
        "1. Only titles of the pool: they are cleared for this channel, language and state, for the whole week.",
        "2. A title never restarts within 24 hours of the end of its last airing. Episodes of a series play in order.",
        "3. A film is on air for its length plus its breaks, by the rule in use (see Breaks inside a film), and a break is filled with ads and promos. "
        "Episodes of one series are played back to back in blocks of up to 2 hours, with 6 ad minutes for every started hour of the block, not for each episode.",
        "4. To reach a daypart start (for example a film at 19:00), fill the gap with the next episode of the same series if it fits, then a "
        "shorter episode of another planned theme, then extra ad minutes, at most 10. A bigger gap is an error.",
        f"5. **Weekend peak:** on {' and '.join(d.strftime('%A %d %B') for d in weekend)}, the prime-time daypart must start with a film that "
        f"has not aired for at least {recent} days (a film that never aired counts). Among those, prefer the better track record and the planned theme with the least airtime so far that day.",
        "6. The last slot is cut at 24:00 on the last day.",
        "7. Not decided yet: whether episodes also get breaks by the film rule. Until it is decided, use rule 3.",
        "",
        "## Files and columns",
        f"`{channel}_schedule_pool_stage6.csv`, one row for each usable title:",
        "`title_id, title, kind` (film or episode), `series_id, episode_no`, `year, genre, duration_min`, `slot_minutes` (length plus 6 ad minutes for every started hour), "
        "`on_air_minutes` (a film with its breaks, an episode as its slot), `theme` (its own theme), `theme_score` (stage 3 points under that theme), "
        "`other_themes_dropped` (how many other themes it also fit), `in_plan`, `rights_holder`, `window` (the licence window, which covers the whole week).",
        "",
        f"`{channel}_film_track_record_stage6.csv`, one row for each usable film, from the telecast history of the last six weeks:",
        "`airings, hours, avg_hours_per_airing` (how often and how much it was watched), `first_aired, last_aired, days_since` (blank if never aired), "
        "`weekday_airings, weekend_airings, weekend_peak_airings`, `best_daypart`, and the film's `theme` and `in_plan`.",
        f"Films not aired for {recent} days or more: {sum((not r['days_since']) or int(r['days_since']) >= recent for r in record)} of {len(record)}; "
        f"never aired: {sum(not r['days_since'] for r in record)}.",
        "",
        "## Tools (code, exact; use them instead of guessing)",
        "- `list_titles(theme, kind)`: usable titles of a planned theme, with length and on-air minutes.",
        "- `series_episodes(series_id)`: the episodes of a series in order, and which one plays next.",
        "- `film_record(title_id)`: one film's track record.",
        "- `fresh_films(days, theme, on_date)`: films not aired for that many days before a date, counting this week's airings, best average hours first.",
        "- `break_plan(title_id, daypart)`: where the breaks of a film fall, the ad spots in each, and how long the film is on air.",
        "- `fill_gap(minutes, themes)`: the next episode of each series that fits a gap.",
        "- `check_day(day, draft)`: runs every rule on a draft day (day 0 is the first day) and returns the errors and where each film starts; fix them until it returns none.",
        'A draft day is an ordered list of items: `{"title_id": "T0199"}` or `{"pad_minutes": 5}` (extra ad minutes, at most 10, to reach a daypart start).',
        "A day starts where the previous day's last title ended, so a title may run past midnight.",
        "",
        "Viewing hours and the track record are simulated, with a dummy time-of-day demand.",
        "",
    ]
    return "\n".join(lines)


def build_prompt(
    channel: str,
    src: Path = DATA / "in",
    out: Path = DATA / "output",
    template: str | None = None,
) -> str:
    """The full instructions of the day-planning agent: prompts/schedule_day_agent.md (or the template given) with this channel's brief."""
    brief = build_brief(channel, src, out)
    if template:
        return fill_prompt(template, "schedule_day_agent", brief=brief)
    return load_prompt("schedule_day_agent", brief=brief)


def main(channel: str) -> str:
    text = build_brief(channel)
    stage_path(DATA / "output", f"{channel}_agent_brief_stage6.md").write_text(
        text, encoding="utf-8"
    )
    return text


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    ap.add_argument("--channel", nargs="+", help=CHANNEL_HELP)
    a = ap.parse_args()
    for cid in pick(a.channel):
        print(main(cid))
