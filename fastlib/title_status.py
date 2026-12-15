"""Title status: pause a title that performs poorly, try it again later, retire it if it is still poor.

For each film (and each series of episodes) of a channel, every airing in the history is compared with the viewing hours EXPECTED
for it (a film in prime time is expected to draw more than one at 3 a.m.). The expected hours come from `expected_model`:
  ml      a regression (least squares on log hours, no library) fitted on the channel's history: kind, daypart, weekend
  median  the channel's median hours for the kind, scaled by the daypart factor of in/time_demand.json
An airing's score is actual / expected. A title is judged on each `poor_min_airings` airings; their mean score under `poor_share` is poor.
The ladder, in time order:
  active   -> poor            paused for `pause_weeks` weeks (strike 1)
  paused   -> after the pause retry: its next airings are judged again; good -> active (strikes reset), poor -> strike 2 -> retired
  retired  never scheduled again.
Airings that fall inside a pause are ignored (the history is not made by this ladder).
Writes out/<channel>_title_status_stage6.csv; schedule_pool.py leaves out retired titles and titles paused on the first day of the week.

    The ladder has its own entry point (it is not a stage of main.py). Run it before the schedule when you want the pool to use it:
    python tests/code-test/title_status.py [--channel FC01]
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from statistics import mean, median

from fastlib.channels import CHANNEL_HELP, pick
from fastlib.paths import setting_file
from fastlib.schedule_settings import load_settings
from fastlib.stages import stage_path
from fastlib.week_clock import daypart_of

HERE = Path(__file__).parent
DATA = HERE.parent / "data" / "out"
LAUNCH_OFFSET_DAYS = 7
COLUMNS = [
    "key", "kind", "title_id", "series_id", "title", "status", "strikes", "paused_until", "airings", "judged_score", "last_score", "reason",
]  # fmt: skip


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


# ------------------------------------------------------------ expected hours


def _parts(h: dict[str, str], slots: list[dict]) -> tuple[str, bool]:
    hour, minute = h["start"].split(":")
    weekend = date.fromisoformat(h["date"]).weekday() >= 5
    return daypart_of(int(hour) * 60 + int(minute), slots), weekend


def _features(h: dict[str, str], slots: list[dict]) -> list[float]:
    daypart, weekend = _parts(h, slots)
    return [
        1.0,
        float(h["kind"] != "film"),
        float(weekend),
        *(float(daypart == s["name"]) for s in slots[1:]),
    ]


def _solve(a: list[list[float]], b: list[float]) -> list[float]:
    """Gaussian elimination for a x = b."""
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        m[c], m[p] = m[p], m[c]
        for r in range(n):
            if r != c and m[c][c]:
                f = m[r][c] / m[c][c]
                m[r] = [x - f * y for x, y in zip(m[r], m[c], strict=True)]
    return [m[i][n] / m[i][i] if m[i][i] else 0.0 for i in range(n)]


def _fit_median(history: list[dict[str, str]], slots: list[dict]):
    factor = {s["name"]: s for s in slots}
    kind = lambda h: "film" if h["kind"] == "film" else "episode"  # noqa: E731
    base = {
        k: median(
            float(h["viewing_hours"]) / factor[_parts(h, slots)[0]][k]
            for h in history
            if kind(h) == k
        )
        for k in ("film", "episode")
    }
    return lambda h: base[kind(h)] * factor[_parts(h, slots)[0]][kind(h)]


def _fit_regression(history: list[dict[str, str]], slots: list[dict]):
    xs = [_features(h, slots) for h in history]
    ys = [math.log(max(float(h["viewing_hours"]), 1.0)) for h in history]
    n = len(xs[0])
    ridge = 1e-3  # keeps the system solvable when a daypart has no airing
    a = [
        [sum(x[i] * x[j] for x in xs) + (ridge if i == j else 0) for j in range(n)]
        for i in range(n)
    ]
    w = _solve(
        a, [sum(x[i] * y for x, y in zip(xs, ys, strict=True)) for i in range(n)]
    )
    return lambda h: math.exp(
        sum(wi * xi for wi, xi in zip(w, _features(h, slots), strict=True))
    )


# The place for a future model. A model is a function (history rows, dayparts) -> (airing row -> expected viewing hours).
# Add it here under a name, then set "expected_model" to that name in in/schedule_settings.json. The ladder below does not change.
# shortcut: only the regression and the median exist, add LightGBM or scikit-learn here once there is 1-2 years of real viewing logs.
EXPECTED_MODELS = {"ml": _fit_regression, "median": _fit_median}


def fit_expected(history: list[dict[str, str]], slots: list[dict], model: str = "ml"):
    """A function airing -> expected viewing hours, fitted on `history` by the model named in EXPECTED_MODELS."""
    if model not in EXPECTED_MODELS:
        raise KeyError(
            f"unknown expected_model {model!r}; choose from {sorted(EXPECTED_MODELS)}"
        )
    return EXPECTED_MODELS[model](history, slots)


# ------------------------------------------------------------------ the ladder


def ladder(scores: list[tuple[date, float]], s: dict, as_of: date) -> dict:
    """Walks one title's (date, score) airings in time order. Returns its status as of `as_of`."""
    state, strikes, until, batch, last = "active", 0, None, [], None
    judged = None
    for d, score in sorted(scores):
        if d > as_of:
            break
        if state == "paused":
            if d < until:
                continue
            state = "retry"
        batch.append(score)
        last = score
        if len(batch) < int(s["poor_min_airings"]):
            continue
        judged, batch = mean(batch), []
        if judged < s["poor_share"]:
            strikes += 1
            if strikes >= int(s["strikes_to_retire"]):
                state = "retired"
                break
            state, until = "paused", d + timedelta(weeks=int(s["pause_weeks"]))
        else:
            state, strikes = "active", 0
    if state == "paused" and as_of >= until:
        state = "retry"
    return {
        "status": state, "strikes": strikes, "paused_until": str(until) if state == "paused" else "",
        "judged_score": judged, "last_score": last,
    }  # fmt: skip


def reason(st: dict, s: dict) -> str:
    share = (
        f"{100 * st['judged_score']:.0f}% of expected"
        if st["judged_score"] is not None
        else "no judged airings"
    )
    return {
        "retired": f"still poor ({share}) after a retry",
        "paused": f"poor ({share}); rests until {st['paused_until']}",
        "retry": "rested; its next airings decide",
        "active": f"fine ({share})"
        if st["judged_score"] is not None
        else "not judged yet",
    }[st["status"]]


def title_status(
    channel: str, src: Path, as_of: date, settings: dict | None = None
) -> list[dict[str, str]]:
    s = settings or load_settings(setting_file(src, "schedule_settings.json"))
    slots = json.loads(
        (setting_file(src, "time_demand.json")).read_text(encoding="utf-8")
    )["dayparts"]
    history = [
        h
        for h in read(src / "channel/telecast_history.csv")
        if h["channel_id"] == channel
    ]
    expected = fit_expected(history, slots, s["expected_model"])
    groups: dict[str, list] = defaultdict(list)
    for h in history:
        key = h["title_id"] if h["kind"] == "film" else h["series_id"]
        groups[key].append(
            (date.fromisoformat(h["date"]), float(h["viewing_hours"]) / expected(h), h)
        )
    rows = []
    for key, items in groups.items():
        st = ladder([(d, sc) for d, sc, _ in items], s, as_of)
        h = items[0][2]
        rows.append({
            "key": key, "kind": h["kind"], "title_id": h["title_id"] if h["kind"] == "film" else "", "series_id": h["series_id"],
            "title": h["title"] if h["kind"] == "film" else h["series_id"], "status": st["status"], "strikes": str(st["strikes"]),
            "paused_until": st["paused_until"], "airings": str(len(items)),
            "judged_score": "" if st["judged_score"] is None else f"{st['judged_score']:.2f}",
            "last_score": "" if st["last_score"] is None else f"{st['last_score']:.2f}", "reason": reason(st, s),
        })  # fmt: skip
    order = {"retired": 0, "paused": 1, "retry": 2, "active": 3}
    return sorted(rows, key=lambda r: (order[r["status"]], r["key"]))


def excluded(rows: list[dict[str, str]], first_day: date) -> set[str]:
    """Keys (title_id of a film, series_id of a series) that must not be scheduled in a week starting `first_day`."""
    return {
        r["key"]
        for r in rows
        if r["status"] == "retired"
        or (
            r["status"] == "paused"
            and date.fromisoformat(r["paused_until"]) > first_day
        )
    }


def main(
    channel: str, src: Path = DATA / "in", out: Path = DATA / "output"
) -> list[dict[str, str]]:
    as_of = date.fromisoformat(
        json.loads((src / "meta.json").read_text(encoding="utf-8"))["as_of_date"]
    )
    rows = title_status(channel, src, as_of)
    with (stage_path(out, f"{channel}_title_status_stage6.csv")).open(
        "w", encoding="utf-8", newline=""
    ) as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return rows


def report(cid: str, rows: list[dict[str, str]]) -> None:
    print(cid)
    counts: dict[str, int] = defaultdict(int)
    for r in rows:
        counts[r["status"]] += 1
    print(dict(counts))
    for r in rows:
        if r["status"] != "active":
            print(
                f"  {r['status']:8} {r['key']:6} {r['title'][:24]:24} strikes {r['strikes']} airings {r['airings']:>3}  {r['reason']}"
            )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    ap.add_argument("--channel", nargs="+", help=CHANNEL_HELP)
    for cid in pick(ap.parse_args().channel):
        report(cid, main(cid))
