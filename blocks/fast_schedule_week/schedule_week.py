"""Stage 6: plans the channel's week, day by day, and writes it.

For each day the agent (prompts/schedule_day_agent.md + the channel brief, and the tools of schedule_tools.py) proposes the ordered
titles. Code checks the answer with Week.check_day. A day that fails is sent back to the agent with its errors, up to
`agent_retries` times; a day the agent cannot fix, or every day when there is no model, is built by `fallback_day`, a rule-based
builder. The week is then checked as a whole. Settings: in/schedule_settings.json (plan_themes, recent_days, ...).

Writes, for each channel:
  out/<channel>_schedule_stage6.csv         one row for each airing: day, clock times, daypart, title, theme, ad minutes, source
  out/<channel>_schedule_breaks_stage6.csv  one row for each break inside a film: where it falls and how many ad spots it holds
  out/<channel>_schedule_summary_stage6.json the checks, the theme shares, the weekend peak films, how each day was made

    python tests/code-test/schedule_week.py [--channel FC01] [--no-agent]
"""

from __future__ import annotations

import argparse
import csv
import itertools
import json
import random
from datetime import timedelta
from pathlib import Path

from pydantic import BaseModel

from contract.agent import Agent  # noqa: E402
from contract.model import (
    Model,  # noqa: E402
    make_model,  # noqa: E402
)

from .agent_brief import build_prompt  # noqa: E402
from .break_plan import ad_spots  # noqa: E402
from .channels import CHANNEL_HELP, pick
from .env import load_env  # noqa: E402
from .schedule_tools import load_week, make_tools  # noqa: E402
from .stages import stage_path
from .week_clock import DAY, Week, clock_text, daypart_of, layout  # noqa: E402

HERE = Path(__file__).resolve().parents[1]
DATA = HERE.parent / "data" / "out"
FALLBACK_TRIES = 80


class DayPlan(BaseModel):
    day: int
    items: list[dict]
    notes: str = ""


# ---------------------------------------------------------------- the rule-based builder


class DayBuilder:
    """Builds one day from rules alone: themes in turn (the one with the least airtime first), films in the evening and at night,
    episodes by day, and on a weekend a landing on the start of prime time with a fresh film."""

    def __init__(self, week: Week, day: int, rng: random.Random) -> None:
        self.week, self.day, self.rng = week, day, rng
        self.start = week.start_minute(day)
        self.end_of_day = (day + 1) * DAY
        self.prime = day * DAY + week.prime_start()
        self.weekend = (week.first_day + timedelta(days=day)).weekday() >= 5
        self.rank = {t: i for i, t in enumerate(sorted(week.planned))}
        self.block = week.s("episode_block_minutes")
        self.pad_max = week.s("pad_max_minutes")

    def rows(self, draft: list[dict]) -> list[dict]:
        return layout(
            draft,
            self.start,
            self.week.pool,
            self.week.rules,
            self.week.slots,
            self.block,
        )

    def state(
        self, draft: list[dict]
    ) -> tuple[float, dict[str, float], dict[str, float], dict[str, int]]:
        """(clock, minutes on air by theme this week so far, last end by title, last episode played by series) after the draft."""
        rows = self.rows(draft)
        clock = rows[-1]["end"] if rows else self.start
        minutes = {t: 0.0 for t in self.week.planned}
        last_end: dict[str, float] = {}
        last_ep: dict[str, int] = {}
        for a in [*self.week.airings, *rows]:
            if a["title_id"]:
                last_end[a["title_id"]] = a["end"]
            if a["kind"] == "episode":
                last_ep[a["series_id"]] = int(a["episode_no"] or 0)
        for r in [
            *self.week.airings,
            *rows,
        ]:  # the whole week so far, so the week's themes come out balanced and not only the day's
            if r["theme"] in minutes:
                minutes[r["theme"]] += r["end"] - r["start"]
        return clock, minutes, last_end, last_ep

    def films(self, draft: list[dict], theme: str | None = None) -> list[dict]:
        clock, _, last_end, _ = self.state(draft)
        used = {i["title_id"] for i in draft if "title_id" in i}
        out = [
            t
            for t in self.week.pool.values()
            if t["kind"] == "film"
            and t["theme"] in self.week.planned
            and (theme is None or t["theme"] == theme)
            and t["title_id"] not in used
            and clock - last_end.get(t["title_id"], -10 * DAY) >= DAY
        ]
        self.rng.shuffle(out)
        return out

    def episodes(self, draft: list[dict], theme: str | None = None) -> list[dict]:
        """The next episode of each planned series (after the last one played), if it may air."""
        clock, _, last_end, last_ep = self.state(draft)
        by_series: dict[str, list[dict]] = {}
        for t in self.week.pool.values():
            if (
                t["kind"] == "episode"
                and t["theme"] in self.week.planned
                and (theme is None or t["theme"] == theme)
            ):
                by_series.setdefault(t["series_id"], []).append(t)
        out = []
        for eps in by_series.values():
            eps.sort(key=lambda t: int(t["episode_no"] or 0))
            numbers = [int(e["episode_no"] or 0) for e in eps]
            last = last_ep.get(eps[0]["series_id"])
            nxt = (
                eps[(numbers.index(last) + 1) % len(eps)] if last in numbers else eps[0]
            )
            if clock - last_end.get(nxt["title_id"], -10 * DAY) >= DAY:
                out.append(nxt)
        self.rng.shuffle(out)
        return out

    def pick(
        self, draft: list[dict], prefer: str, themes: list[str] | None = None
    ) -> dict | None:
        _, minutes, _, _ = self.state(draft)
        for theme in sorted(
            themes or self.week.planned, key=lambda t: (minutes[t], self.rank[t])
        ):
            first, second = (
                (self.films, self.episodes)
                if prefer == "film"
                else (self.episodes, self.films)
            )
            for source in (first, second):
                found = source(draft, theme)
                if found:
                    return {"title_id": found[0]["title_id"]}
        return None

    def prefer(self, clock: float) -> str:
        hour = (clock % DAY) / 60
        return "episode" if 5 <= hour < 16 else "film"

    def land(self, draft: list[dict]) -> list[dict] | None:
        """Up to three more items after which the clock is within the pad of the start of prime time (a pad is added if it is early)."""
        window = (self.prime - self.pad_max, self.prime + self.pad_max)
        clock = self.state(draft)[0]
        options = [
            {"title_id": t["title_id"]}
            for t in self.films(draft)[:8] + self.episodes(draft)
        ]
        for depth in (1, 2, 3):
            for combo in itertools.islice(itertools.permutations(options, depth), 4000):
                if len({c["title_id"] for c in combo}) < depth:
                    continue
                end = self.rows([*draft, *combo])[-1]["end"]
                if window[0] <= end <= window[1] and end >= clock:
                    return [
                        *combo,
                        *(
                            [{"pad_minutes": round(self.prime - end, 2)}]
                            if end < self.prime
                            else []
                        ),
                    ]
        return None

    def build(self) -> list[dict]:
        draft: list[dict] = []
        landed = not self.weekend
        while True:
            clock = self.state(draft)[0]
            if clock >= self.end_of_day:
                return draft
            if not landed and clock < self.prime:
                if self.prime - clock <= 300:
                    more = self.land(draft)
                    if more is None:
                        return draft  # cannot land: the check will say so and the day is tried again
                    draft += more
                    clock = self.state(draft)[0]
                else:
                    item = self.pick(draft, self.prefer(clock))
                    if item is None:
                        return draft
                    draft.append(item)
                    continue
            if not landed:
                opening = self._opening_film(draft)
                if opening is None:
                    return draft
                draft.append(opening)
                landed = True
                continue
            item = self.pick(draft, self.prefer(clock))
            if item is None:
                return draft
            draft.append(item)

    def _opening_film(self, draft: list[dict]) -> dict | None:
        rows = self.rows(draft)
        on = self.week.first_day + timedelta(days=self.day)
        _, minutes, _, _ = self.state(draft)
        for theme in sorted(
            self.week.planned, key=lambda t: (minutes[t], self.rank[t])
        ):
            fresh = [
                f
                for f in self.films(draft, theme)
                if self.week.fresh(f["title_id"], on, [*self.week.airings, *rows])
            ]
            if fresh:
                return {"title_id": fresh[0]["title_id"]}
        return None


def fallback_day(week: Week, day: int, seed: int = 0) -> tuple[list[dict], dict]:
    """The best day the rules alone can build in FALLBACK_TRIES tries (a different order of choices each try)."""
    best: tuple[int, list[dict], dict] | None = None
    for attempt in range(FALLBACK_TRIES):
        draft = DayBuilder(week, day, random.Random(seed * 1000 + attempt)).build()
        check = week.check_day(day, draft)
        if best is None or len(check["errors"]) < best[0]:
            best = (len(check["errors"]), draft, check)
        if check["ok"]:
            break
    assert best is not None
    return best[1], best[2]


# ---------------------------------------------------------------- the agent


def agent_day(
    model: Model, week: Week, track: list[dict[str, str]], prompt: str, day: int
) -> tuple[list[dict] | None, int, list[str]]:
    """Asks the agent for a day, sends it back with the errors up to `agent_retries` times. (items or None, attempts, last errors)."""
    agent = Agent(
        model,
        system=prompt,
        tools=make_tools(week, track),
        answer_model=DayPlan,
        max_steps=int(week.s("agent_max_steps")),
        max_tokens=3000,
        observation_chars=6000,
    )
    date = week.first_day + timedelta(days=day)
    task = f"Plan day {day}, {date} ({date.strftime('%A')}). It starts at {clock_text(week.start_minute(day), week.first_day)}. Call check_day on your draft before you answer."
    need = week.s("min_theme_share_percent") / 100 * week.days * DAY
    left = week.days - day
    asked = {
        th: round(
            1.1
            * max(
                0.0,
                need
                - sum(r["end"] - r["start"] for r in week.airings if r["theme"] == th),
            )
            / left
        )
        for th in sorted(week.planned)
    }
    task += f" To end the week with at least {week.s('min_theme_share_percent'):.0f}% for every planned theme, this day should carry at least these minutes of each theme: {asked}."
    errors: list[str] = []
    attempts = 0
    for attempts in range(1, int(week.s("agent_retries")) + 2):
        run = agent.run(task)
        if run.answer is not None:
            check = week.check_day(day, run.answer.items)
            if check["ok"]:
                return run.answer.items, attempts, []
            errors = check["errors"]
            task += f"\nYour answer failed the check: {'; '.join(errors[:6])}. Plan the day again and fix these."
        else:
            errors = [f"no answer ({run.stop_reason}) {run.error}"]
            task += f"\nYou gave no answer ({run.stop_reason}). Give a final_answer with the day's items."
    return None, attempts, errors


# ---------------------------------------------------------------- the week


def plan_week(
    week: Week,
    track: list[dict[str, str]],
    model: Model | None,
    prompt: str = "",
    only_unclear: bool = False,
) -> list[dict]:
    """Plans all days in order and commits each. Returns what happened for each day.
    With only_unclear the rules build the day first and the agent is asked only when that day fails the checks."""
    log = []
    for day in range(week.days):
        source, attempts, errors, items = "fallback", 0, [], None
        if only_unclear and model is not None:
            draft, ruled = fallback_day(week, day, seed=day)
            if ruled["ok"]:
                items = draft
        if model is not None and items is None:
            items, attempts, errors = agent_day(model, week, track, prompt, day)
            if items is not None:
                source = "agent"
        if items is None:
            items, check = fallback_day(week, day, seed=day)
            errors = check["errors"]
        check = week.check_day(day, items)
        for r in check["rows"]:
            r["source"] = source
        week.commit(check["rows"])
        log.append(
            {
                "day": day,
                "date": str(week.first_day + timedelta(days=day)),
                "source": source,
                "agent_attempts": attempts,
                "ok": check["ok"],
                "errors": check["errors"],
                "agent_errors": errors
                if source == "fallback" and model is not None
                else [],
            }
        )
    return log


SCHEDULE_COLUMNS = [
    "day", "date", "weekday", "start", "end", "start_clock", "end_clock", "daypart", "kind", "title_id", "title", "theme", "series_id", "episode_no",
    "content_min", "ad_min", "breaks", "break_rule", "source",
]  # fmt: skip
BREAK_COLUMNS = [
    "title_id",
    "title",
    "break_no",
    "film_minute",
    "start",
    "end",
    "start_clock",
    "minutes",
    "ad_spots",
    "daypart",
]


def schedule_rows(week: Week) -> tuple[list[dict], list[dict]]:
    total = week.days * DAY
    rows, breaks = [], []
    for a in sorted(week.airings, key=lambda r: r["start"]):
        if a["start"] >= total:
            continue
        d = int(a["start"] // DAY)
        date = week.first_day + timedelta(days=d)
        part_breaks = [p for p in a["parts"] if p["part"] == "break"]
        rows.append({
            "day": d, "date": str(date), "weekday": date.strftime("%A"), "start": round(a["start"], 1), "end": round(min(a["end"], total), 1),
            "start_clock": clock_text(a["start"], week.first_day), "end_clock": clock_text(min(a["end"], total), week.first_day), "daypart": daypart_of(a["start"] % DAY, week.slots),
            "kind": a["kind"], "title_id": a["title_id"], "title": a["title"], "theme": a["theme"], "series_id": a["series_id"], "episode_no": a["episode_no"],
            "content_min": round(a["content"], 1), "ad_min": round(a["ads"], 1), "breaks": len(part_breaks), "break_rule": a["rule"], "source": a.get("source", ""),
        })  # fmt: skip
        for n, p in enumerate(part_breaks, start=1):
            film_minute = next(
                (
                    q["film_to"]
                    for q in a["parts"]
                    if q["part"] == "film" and q["to"] == p["from"]
                ),
                "",
            )
            minutes = p["to"] - p["from"]
            breaks.append({
                "title_id": a["title_id"], "title": a["title"], "break_no": n, "film_minute": film_minute, "start": round(p["from"], 1), "end": round(p["to"], 1),
                "start_clock": clock_text(p["from"], week.first_day), "minutes": minutes, "ad_spots": ad_spots(minutes, week.rules["ad"]["spot_seconds"]), "daypart": daypart_of(p["from"] % DAY, week.slots),
            })  # fmt: skip
    return rows, breaks


def summary(week: Week, log: list[dict], model: Model | None) -> dict:
    result = week.check_week()
    peaks = []
    for d in range(week.days):
        if (week.first_day + timedelta(days=d)).weekday() >= 5:
            prime = d * DAY + week.prime_start()
            film = next(
                (
                    a
                    for a in week.airings
                    if a["kind"] == "film"
                    and prime <= a["start"] <= prime + week.s("pad_max_minutes")
                ),
                None,
            )
            peaks.append(
                {
                    "date": str(week.first_day + timedelta(days=d)),
                    "title_id": film["title_id"] if film else None,
                    "title": film["title"] if film else None,
                    "theme": film["theme"] if film else None,
                    "starts": clock_text(film["start"], week.first_day)
                    if film
                    else None,
                }
            )
    return {
        "week": {"first_day": str(week.first_day), "days": week.days}, "planned_themes": sorted(week.planned), "week_check": result, "weekend_peak_films": peaks, "days": log,
        "days_by_agent": sum(d["source"] == "agent" for d in log), "days_by_fallback": sum(d["source"] == "fallback" for d in log), "all_days_ok": all(d["ok"] for d in log),
        "model": model.label if model else None, "model_calls": len(model.calls) if model else 0, "model_cost_usd": round(sum(c.cost_usd for c in model.calls), 4) if model else 0.0,
    }  # fmt: skip


def main(
    channel: str,
    use_agent: bool = True,
    model: Model | None = None,
    src: Path = DATA / "in",
    out: Path = DATA / "output",
    template: str | None = None,
    only_unclear: bool = False,
) -> dict:
    week, track = load_week(channel, src, out)
    if use_agent and model is None:
        model = make_model(load_env(HERE.parent / ".env"))
    model = model if use_agent else None
    prompt = build_prompt(channel, src, out, template) if model is not None else ""
    log = plan_week(week, track, model, prompt, only_unclear)
    rows, breaks = schedule_rows(week)
    for name, columns, data in (
        (f"{channel}_schedule_stage6.csv", SCHEDULE_COLUMNS, rows),
        (f"{channel}_schedule_breaks_stage6.csv", BREAK_COLUMNS, breaks),
    ):
        with stage_path(out, name).open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=columns, lineterminator="\n")
            w.writeheader()
            w.writerows(data)
    doc = summary(week, log, model)
    (stage_path(out, f"{channel}_schedule_summary_stage6.json")).write_text(
        json.dumps(doc, indent=2) + "\n", encoding="utf-8"
    )
    return doc


def report(cid: str, doc: dict) -> None:
    print(cid)
    print(
        f"model: {doc['model'] or 'none'}; days by agent {doc['days_by_agent']}, by fallback {doc['days_by_fallback']}; every day ok: {doc['all_days_ok']}; week ok: {doc['week_check']['ok']}"
    )
    for d in doc["days"]:
        print(
            f"  day {d['day']} {d['date']} {d['source']:8} attempts {d['agent_attempts']} ok {d['ok']} {'; '.join(d['errors'][:2])}"
        )
    print(
        "  theme shares:",
        doc["week_check"]["share_percent"],
        "| week errors:",
        doc["week_check"]["errors"],
    )
    for p in doc["weekend_peak_films"]:
        print(
            f"  weekend peak {p['date']}: {p['title']} ({p['theme']}) at {p['starts']}"
        )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    ap.add_argument("--channel", nargs="+", help=CHANNEL_HELP)
    ap.add_argument(
        "--no-agent",
        action="store_true",
        help="build every day with the rule-based builder",
    )
    a = ap.parse_args()
    for cid in pick(a.channel):
        report(cid, main(cid, use_agent=not a.no_agent))
