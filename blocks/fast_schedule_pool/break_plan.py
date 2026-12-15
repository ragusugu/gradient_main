"""Break calculator: where the breaks fall inside a film, how long the film is on air, and how many ad spots a break holds.

A rule is a pair: `segment_minutes` of film, then a break of `break_minutes`, and again, with no break after the last segment.
So a film of d minutes has ceil(d / segment) - 1 breaks, at film minutes segment, 2 x segment, ... while that is before the end.
The rules are in in/break_rules.json (a default, any number of named rules, and an optional rule for each daypart); nothing here
is fixed to one rule.

    python tests/code-test/break_plan.py [--film 120] [--target 240]
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
DATA = HERE.parent / "data" / "out"


def load_rules(path: Path = DATA / "settings/break_rules.json") -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def rule_for(rules: dict, daypart: str | None = None) -> dict[str, float]:
    """The rule of a daypart, or the default rule."""
    name = rules["by_daypart"].get(daypart or "", rules["default"])
    return {"name": name, **rules["rules"][name]}


def break_marks(film_minutes: float, segment: float) -> list[float]:
    """Film minutes at which a break starts: segment, 2 x segment, ... while strictly before the end of the film."""
    if segment <= 0:
        raise ValueError("segment_minutes must be above 0")
    return [segment * k for k in range(1, math.ceil(film_minutes / segment))]


def on_air_minutes(film_minutes: float, segment: float, break_minutes: float) -> float:
    """The film plus all its breaks."""
    return film_minutes + len(break_marks(film_minutes, segment)) * break_minutes


def timeline(
    film_minutes: float, segment: float, break_minutes: float
) -> list[dict[str, float | str]]:
    """The airing in order: film parts and breaks, each with its start and end on the airing's own clock (minutes from its start)
    and, for a film part, the film minutes it shows."""
    parts: list[dict[str, float | str]] = []
    clock = shown = 0.0
    for mark in [*break_marks(film_minutes, segment), film_minutes]:
        parts.append(
            {
                "part": "film",
                "from": clock,
                "to": clock + mark - shown,
                "film_from": shown,
                "film_to": mark,
            }
        )
        clock += mark - shown
        shown = mark
        if mark < film_minutes:
            parts.append({"part": "break", "from": clock, "to": clock + break_minutes})
            clock += break_minutes
    return parts


def break_for_target(
    film_minutes: float, segment: float, target_on_air: float
) -> float:
    """The break length that makes the film last `target_on_air` minutes on air with this segment length (0 if there are no breaks)."""
    n = len(break_marks(film_minutes, segment))
    return (target_on_air - film_minutes) / n if n else 0.0


def ad_spots(break_minutes: float, spot_seconds: float = 30) -> int:
    """Whole ad spots that fit in a break."""
    return int(break_minutes * 60 // spot_seconds)


def expected_sold(spots: int, fill_rate: float) -> float:
    """Spots expected to be sold at a fill rate (a share between 0 and 1); the rest carry promos."""
    return spots * fill_rate


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    ap.add_argument("--film", type=float, default=120, help="film length in minutes")
    ap.add_argument(
        "--target",
        type=float,
        default=240,
        help="on-air minutes you want for that film",
    )
    a = ap.parse_args()
    rules = load_rules()
    spot = rules["ad"]["spot_seconds"]
    print(
        f"A film of {a.film:g} minutes, ad spots of {spot} seconds (default rule {rules['default']}):\n"
    )
    for name, r in rules["rules"].items():
        seg, brk = r["segment_minutes"], r["break_minutes"]
        n = len(break_marks(a.film, seg))
        total = on_air_minutes(a.film, seg, brk)
        print(
            f"rule {name}: {n} breaks of {brk:g} min at film minutes {', '.join(f'{m:g}' for m in break_marks(a.film, seg))}"
        )
        print(
            f"  on air {total:g} min ({total / 60:.2f} h), breaks are {100 * (total - a.film) / total:.0f}% of it, {ad_spots(brk, spot)} ad spots per break"
        )
        print(
            f"  to be on air {a.target:g} min with {seg:g}-minute segments the break must be {break_for_target(a.film, seg, a.target):.1f} min"
        )
