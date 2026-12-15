"""The settings of the schedule stage, read from in/schedule_settings.json. Any key that is missing takes its default here.

channel_language          the channels a run is for: all channels of this language in in/channel/channels.csv (ta, te, ml, kn)
plan_themes               how many themes the week is planned on (3, 4, 5 ... the 20% rule decides which)
min_theme_share_percent   a theme is planned only if its titles can fill this share of the week, and each planned theme gets at least this share
recent_days               a film that opens a weekend peak must not have aired for this many days
pad_max_minutes           the most extra ad minutes a pad may add to reach a daypart start
max_spill_minutes         how far a day's last title may run into the next day
episode_block_minutes     the most content of one block of episodes of a series
every_theme_every_day     whether every planned theme must be on air in every day
agent_retries             how many times a day is sent back to the agent with its errors before the fallback builds it
agent_max_steps           tool calls the agent may use for one attempt at a day
poor_share                a title is poor when its airings got less than this share of the viewing hours expected for them
poor_min_airings          airings judged together (and needed before a title can be called poor)
pause_weeks               weeks a poor title rests before it gets another try
strikes_to_retire         poor results (a first one, then each failed retry) after which a title is retired for good
predict_max_themes        the most themes the predict pipeline suggests for one event
predict_min_word_length   the shortest word the keyword match uses between an event and a theme
event_lookahead_weeks     how many weeks from the launch week predict/main.py looks ahead for festivals and other events
event_near_days           an event starting within this many days of the launch week makes its calendar theme source "event"; later ones "predict"
event_lead_days           days before an event that its calendar theme is already live
expected_model            how the expected viewing hours are found: "ml" (a regression fitted on the channel's history) or "median"
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
DATA = HERE.parent / "data" / "out"
DEFAULTS: dict[str, float | int | bool | str] = {
    "channel_language": "ta",
    "plan_themes": 4,
    "min_theme_share_percent": 20,
    "recent_days": 14,
    "pad_max_minutes": 10,
    "max_spill_minutes": 300,
    "episode_block_minutes": 120,
    "every_theme_every_day": True,
    "agent_retries": 1,
    "agent_max_steps": 25,
    "poor_share": 0.4,
    "poor_min_airings": 3,
    "pause_weeks": 3,
    "strikes_to_retire": 2,
    "expected_model": "ml",
    "event_lookahead_weeks": 12,
    "predict_max_themes": 2,
    "predict_min_word_length": 3,
    "event_near_days": 14,
    "event_lead_days": 3,
}


def load_settings(path: Path = DATA / "settings/schedule_settings.json") -> dict:
    found = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    unknown = sorted(set(found) - set(DEFAULTS) - {"note"})
    if unknown:
        raise KeyError(f"unknown setting(s) in {path.name}: {', '.join(unknown)}")
    return DEFAULTS | {k: v for k, v in found.items() if k != "note"}
