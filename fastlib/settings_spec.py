"""Every variable of the FAST pipeline that a person may see and change, in one table.

A variable lives in one of the input JSON files (in/schedule_settings.json, break_rules.json, ad_demand.json, ad_tiers.json,
time_demand.json). `VARS` says which file and where in it, the type, the bounds, the group and what it means. From this table:
  current(in_dir)          the values now in the files of an input folder
  defaults()               the shipped defaults (defaults.json, written by `python settings_spec.py --write-defaults`)
  apply(in_dir, values)    writes changed values into the files of a run's own copy of the input
  model_for(groups)        a pydantic settings model for the block that uses these groups (typed, with bounds)
  manifest_settings(...)   the same variables for a block's manifest.yaml (shown by the setup page)
Nothing else reads a number that is listed here, so a change in a run reaches the code through the files it already reads.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, create_model

from fastlib.paths import setting_file


@dataclass(frozen=True)
class Var:
    name: str
    file: str
    path: tuple[str, ...]
    kind: str  # int, float, bool, choice, list, map
    group: str
    description: str
    lo: float | None = None
    hi: float | None = None
    choices: tuple[str, ...] = ()
    unit: str = ""


S = "schedule_settings.json"
B = "break_rules.json"
A = "ad_demand.json"
T = "ad_tiers.json"
D = "time_demand.json"
LANGS = ("ta", "te", "ml", "kn")

VARS: list[Var] = [
    Var(
        "channel_language",
        S,
        ("channel_language",),
        "choice",
        "scope",
        "The channels of this language are planned (ta Tamil, te Telugu, ml Malayalam, kn Kannada).",
        choices=LANGS,
    ),
    Var(
        "plan_themes",
        S,
        ("plan_themes",),
        "int",
        "plan",
        "How many themes a week is planned on.",
        1,
        8,
    ),
    Var(
        "min_theme_share_percent",
        S,
        ("min_theme_share_percent",),
        "float",
        "plan",
        "A theme is planned only if its titles fill this share of the week, and each planned theme gets at least this share.",
        0,
        50,
        unit="%",
    ),
    Var(
        "recent_days",
        S,
        ("recent_days",),
        "int",
        "week",
        "A film that opens a weekend peak must not have aired for this many days.",
        0,
        60,
        unit="days",
    ),
    Var(
        "pad_max_minutes",
        S,
        ("pad_max_minutes",),
        "int",
        "week",
        "The most extra ad minutes a pad may add to reach a daypart start.",
        0,
        60,
        unit="min",
    ),
    Var(
        "max_spill_minutes",
        S,
        ("max_spill_minutes",),
        "int",
        "week",
        "How far a day's last title may run into the next day.",
        0,
        720,
        unit="min",
    ),
    Var(
        "episode_block_minutes",
        S,
        ("episode_block_minutes",),
        "int",
        "week",
        "The most content of one block of episodes of a series.",
        30,
        360,
        unit="min",
    ),
    Var(
        "every_theme_every_day",
        S,
        ("every_theme_every_day",),
        "bool",
        "week",
        "Every planned theme must be on air on every day.",
    ),
    Var(
        "agent_retries",
        S,
        ("agent_retries",),
        "int",
        "agent",
        "How many times a day is sent back to the agent with its errors before the rule builder takes it.",
        0,
        5,
    ),
    Var(
        "agent_max_steps",
        S,
        ("agent_max_steps",),
        "int",
        "agent",
        "Tool calls the agent may use for one attempt at a day.",
        5,
        60,
    ),
    Var(
        "poor_share",
        S,
        ("poor_share",),
        "float",
        "ladder",
        "A title is poor when its airings got less than this share of the viewing hours expected.",
        0.05,
        1,
    ),
    Var(
        "poor_min_airings",
        S,
        ("poor_min_airings",),
        "int",
        "ladder",
        "Airings judged together, and needed before a title can be called poor.",
        1,
        10,
    ),
    Var(
        "pause_weeks",
        S,
        ("pause_weeks",),
        "int",
        "ladder",
        "Weeks a poor title rests before another try.",
        1,
        12,
        unit="weeks",
    ),
    Var(
        "strikes_to_retire",
        S,
        ("strikes_to_retire",),
        "int",
        "ladder",
        "Poor results after which a title is retired for good.",
        1,
        5,
    ),
    Var(
        "expected_model",
        S,
        ("expected_model",),
        "choice",
        "ladder",
        "How expected viewing hours are found: ml (a regression on the history) or median.",
        choices=("ml", "median"),
    ),
    Var(
        "event_lookahead_weeks",
        S,
        ("event_lookahead_weeks",),
        "int",
        "events",
        "How many weeks ahead festivals and other events are looked for.",
        1,
        52,
        unit="weeks",
    ),
    Var(
        "event_near_days",
        S,
        ("event_near_days",),
        "int",
        "events",
        "An event starting within this many days of the launch week makes its theme source 'event'; later ones 'predict'.",
        0,
        120,
        unit="days",
    ),
    Var(
        "event_lead_days",
        S,
        ("event_lead_days",),
        "int",
        "events",
        "Days before an event that its theme is already live.",
        0,
        30,
        unit="days",
    ),
    Var(
        "predict_max_themes",
        S,
        ("predict_max_themes",),
        "int",
        "predict",
        "The most themes suggested for one event.",
        1,
        3,
    ),
    Var(
        "predict_min_word_length",
        S,
        ("predict_min_word_length",),
        "int",
        "predict",
        "The shortest word the keyword match uses between an event and a theme.",
        2,
        8,
        unit="letters",
    ),
    Var(
        "break_default",
        B,
        ("default",),
        "choice",
        "breaks",
        "The break rule a film uses unless a daypart has its own.",
        choices=("15/10", "20/12"),
    ),
    Var(
        "rule_15_10_segment",
        B,
        ("rules", "15/10", "segment_minutes"),
        "int",
        "breaks",
        "Rule 15/10: minutes of film between breaks.",
        5,
        60,
        unit="min",
    ),
    Var(
        "rule_15_10_break",
        B,
        ("rules", "15/10", "break_minutes"),
        "int",
        "breaks",
        "Rule 15/10: minutes of one break.",
        1,
        30,
        unit="min",
    ),
    Var(
        "rule_20_12_segment",
        B,
        ("rules", "20/12", "segment_minutes"),
        "int",
        "breaks",
        "Rule 20/12: minutes of film between breaks.",
        5,
        60,
        unit="min",
    ),
    Var(
        "rule_20_12_break",
        B,
        ("rules", "20/12", "break_minutes"),
        "int",
        "breaks",
        "Rule 20/12: minutes of one break.",
        1,
        30,
        unit="min",
    ),
    Var(
        "spot_seconds",
        B,
        ("ad", "spot_seconds"),
        "int",
        "breaks",
        "Length of one ad spot.",
        5,
        120,
        unit="s",
    ),
    Var(
        "fill_rate",
        A,
        ("fill_rate",),
        "map",
        "ads",
        "Share of spots expected to be sold in each daypart (dummy until real sales data).",
    ),
    Var(
        "extra_over_expected",
        A,
        ("extra_over_expected",),
        "int",
        "ads",
        "Ads allowed above the expected sold spots in a break.",
        0,
        10,
    ),
    Var(
        "min_share_of_expected",
        A,
        ("min_share_of_expected",),
        "float",
        "ads",
        "In a peak daypart the first and middle breaks carry at least this share of the expected sold spots.",
        0,
        1,
    ),
    Var(
        "tier_prices",
        T,
        ("tiers",),
        "map",
        "tiers",
        "Price of one spot for gold, silver and bronze (dummy).",
    ),
    Var(
        "peak_dayparts",
        T,
        ("peak_dayparts",),
        "list",
        "tiers",
        "The dayparts that use the peak tier mix.",
    ),
    Var(
        "peak_mix",
        T,
        ("peak_mix",),
        "map",
        "tiers",
        "Gold, silver and bronze shares in a peak daypart (add up to 1).",
    ),
    Var(
        "offpeak_mix",
        T,
        ("offpeak_mix",),
        "map",
        "tiers",
        "Gold, silver and bronze shares outside peak (add up to 1).",
    ),
    Var(
        "tier_tolerance",
        T,
        ("tolerance",),
        "float",
        "tiers",
        "How far the agent may move a tier share from the plan.",
        0,
        0.5,
    ),
    Var(
        "dayparts",
        D,
        ("dayparts",),
        "list",
        "dayparts",
        "The dayparts of the day with how much a film and an episode is watched in each (dummy).",
    ),
]
BY_NAME = {v.name: v for v in VARS}
# tier_prices is shown as {gold: 300, ...}; in the file each tier is {"price": n}
_TIERS = ("gold", "silver", "bronze")


def _get(doc: Any, path: tuple[str, ...]) -> Any:
    for key in path:
        doc = doc[key]
    return doc


def _read(in_dir: Path, file: str) -> dict:
    return json.loads(setting_file(in_dir, file).read_text(encoding="utf-8"))


def current(in_dir: Path) -> dict[str, Any]:
    """The value of every variable now in the files of `in_dir`."""
    docs: dict[str, dict] = {}
    out: dict[str, Any] = {}
    for v in VARS:
        docs.setdefault(v.file, _read(in_dir, v.file))
        value = _get(docs[v.file], v.path)
        out[v.name] = (
            {t: value[t]["price"] for t in value} if v.name == "tier_prices" else value
        )
    return out


def apply(in_dir: Path, values: dict[str, Any]) -> list[str]:
    """Writes the values that differ from the files into `in_dir`; returns the names changed. An unknown name is an error."""
    unknown = sorted(set(values) - set(BY_NAME))
    if unknown:
        raise KeyError(f"unknown setting(s): {', '.join(unknown)}")
    now, docs, changed = current(in_dir), {}, []
    for name, value in values.items():
        if now[name] == value:
            continue
        v = BY_NAME[name]
        docs.setdefault(v.file, _read(in_dir, v.file))
        doc = docs[v.file]
        node = _get(doc, v.path[:-1]) if len(v.path) > 1 else doc
        if name == "tier_prices":
            for t in value:
                node[v.path[-1]][t]["price"] = value[t]
        else:
            node[v.path[-1]] = value
        changed.append(name)
    for file, doc in docs.items():
        (in_dir / file).write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    return changed


def _check(v: Var, value: Any) -> Any:
    """Shape checks a plain type cannot do: maps keep their keys, mixes add up to 1."""
    if v.name in ("peak_mix", "offpeak_mix", "tier_prices") and set(value) != set(
        _TIERS
    ):
        raise ValueError(f"{v.name} needs exactly gold, silver and bronze")
    if v.name in ("peak_mix", "offpeak_mix") and abs(sum(value.values()) - 1) > 0.01:
        raise ValueError(f"{v.name} must add up to 1")
    if v.name == "fill_rate" and not all(0 <= x <= 1 for x in value.values()):
        raise ValueError("fill_rate values are shares between 0 and 1")
    return value


DEFAULTS_FILE = Path(__file__).with_name("defaults.json")


def defaults() -> dict[str, Any]:
    """The shipped default of every variable (defaults.json); a block's manifest and settings model both start from these."""
    return json.loads(DEFAULTS_FILE.read_text(encoding="utf-8"))


def model_for(groups: set[str]) -> type[BaseModel]:
    """A settings model with the variables of `groups`, typed and bounded, with the shipped defaults."""
    now = defaults()
    fields: dict[str, Any] = {}
    for v in VARS:
        if v.group not in groups:
            continue
        py = {
            "int": int,
            "float": float,
            "bool": bool,
            "choice": str,
            "list": list,
            "map": dict,
        }[v.kind]
        kw: dict[str, Any] = {"description": v.description}
        if v.lo is not None:
            kw["ge"] = v.lo
        if v.hi is not None:
            kw["le"] = v.hi
        if v.kind == "choice":
            kw["pattern"] = "^(" + "|".join(v.choices) + ")$"
        fields[v.name] = (py, Field(default=now[v.name], **kw))
    return create_model("FastSettings_" + "_".join(sorted(groups)), **fields)


def validate(values: dict[str, Any]) -> dict[str, Any]:
    """Runs the shape checks over the values that came with a run."""
    for name, value in values.items():
        if name in BY_NAME:
            _check(BY_NAME[name], value)
    return values


def manifest_settings(groups: set[str]) -> dict[str, dict[str, Any]]:
    """The entries of a manifest.yaml `settings:` block for these groups."""
    now = defaults()
    out: dict[str, dict[str, Any]] = {}
    for v in VARS:
        if v.group in groups:
            spec: dict[str, Any] = {
                "default": now[v.name],
                "description": v.description,
                "type": v.kind,
                "group": v.group,
            }
            for k, val in (
                ("min", v.lo),
                ("max", v.hi),
                ("unit", v.unit or None),
                ("choices", list(v.choices) or None),
            ):
                if val is not None:
                    spec[k] = val
            out[v.name] = spec
    return out


if __name__ == "__main__":
    import sys

    if "--write-defaults" in sys.argv:
        DEFAULTS_FILE.write_text(
            json.dumps(
                current(Path(__file__).resolve().parent.parent / "data/out/in"),
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        print(f"wrote {DEFAULTS_FILE}")
