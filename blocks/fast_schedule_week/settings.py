"""The settings of this block: each one with its bounds and shipped default, and where it lives in the settings files.

VARIABLES names the file and the path inside it for each setting that reaches the stage code through the run's own copy of the settings
files (see workspace.apply_settings). The run settings (dataset_dir, run_dir, use_agent, keep_saved) are not in a file.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

VARIABLES: dict[str, tuple[str, tuple[str, ...]]] = {
    "channel_language": ("schedule_settings.json", ("channel_language",)),
    "plan_themes": ("schedule_settings.json", ("plan_themes",)),
    "min_theme_share_percent": ("schedule_settings.json", ("min_theme_share_percent",)),
    "recent_days": ("schedule_settings.json", ("recent_days",)),
    "pad_max_minutes": ("schedule_settings.json", ("pad_max_minutes",)),
    "max_spill_minutes": ("schedule_settings.json", ("max_spill_minutes",)),
    "episode_block_minutes": ("schedule_settings.json", ("episode_block_minutes",)),
    "every_theme_every_day": ("schedule_settings.json", ("every_theme_every_day",)),
    "agent_retries": ("schedule_settings.json", ("agent_retries",)),
    "agent_max_steps": ("schedule_settings.json", ("agent_max_steps",)),
    "break_default": ("break_rules.json", ("default",)),
    "rule_15_10_segment": ("break_rules.json", ("rules", "15/10", "segment_minutes")),
    "rule_15_10_break": ("break_rules.json", ("rules", "15/10", "break_minutes")),
    "rule_20_12_segment": ("break_rules.json", ("rules", "20/12", "segment_minutes")),
    "rule_20_12_break": ("break_rules.json", ("rules", "20/12", "break_minutes")),
    "spot_seconds": ("break_rules.json", ("ad", "spot_seconds")),
    "dayparts": ("time_demand.json", ("dayparts",)),
}
DEFAULTS: dict[str, object] = {
    "channel_language": "ta",
    "plan_themes": 4,
    "min_theme_share_percent": 10,
    "recent_days": 14,
    "pad_max_minutes": 10,
    "max_spill_minutes": 300,
    "episode_block_minutes": 120,
    "every_theme_every_day": True,
    "agent_retries": 1,
    "agent_max_steps": 25,
    "break_default": "15/10",
    "rule_15_10_segment": 15,
    "rule_15_10_break": 10,
    "rule_20_12_segment": 20,
    "rule_20_12_break": 12,
    "spot_seconds": 30,
    "dayparts": [
        {"name": "late night", "from": 0, "to": 5, "film": 0.25, "episode": 0.2},
        {"name": "early morning", "from": 5, "to": 9, "film": 0.5, "episode": 0.9},
        {"name": "morning", "from": 9, "to": 12, "film": 0.7, "episode": 1.0},
        {"name": "afternoon", "from": 12, "to": 16, "film": 0.9, "episode": 1.5},
        {"name": "evening", "from": 16, "to": 19, "film": 1.2, "episode": 1.6},
        {"name": "prime time", "from": 19, "to": 23, "film": 2.2, "episode": 1.8},
        {"name": "night", "from": 23, "to": 24, "film": 0.8, "episode": 0.6},
    ],
}


class Settings(BaseModel):
    channel_language: str = Field(
        default="ta",
        pattern="^(ta|te|ml|kn)$",
        description="The channels of this language are planned (ta Tamil, te Telugu, ml Malayalam, kn Kannada).",
        json_schema_extra={
            "group": "scope",
            "kind": "choice",
            "choices": ["ta", "te", "ml", "kn"],
        },
    )
    plan_themes: int = Field(
        default=4,
        ge=1,
        le=8,
        description="How many themes a week is planned on.",
        json_schema_extra={"group": "plan", "kind": "int"},
    )
    min_theme_share_percent: float = Field(
        default=10,
        ge=0,
        le=50,
        description="A theme is planned only if its titles fill this share of the week, and each planned theme gets at least this share.",
        json_schema_extra={"group": "plan", "kind": "float", "unit": "%"},
    )
    recent_days: int = Field(
        default=14,
        ge=0,
        le=60,
        description="A film that opens a weekend peak must not have aired for this many days.",
        json_schema_extra={"group": "week", "kind": "int", "unit": "days"},
    )
    pad_max_minutes: int = Field(
        default=10,
        ge=0,
        le=60,
        description="The most extra ad minutes a pad may add to reach a daypart start.",
        json_schema_extra={"group": "week", "kind": "int", "unit": "min"},
    )
    max_spill_minutes: int = Field(
        default=300,
        ge=0,
        le=720,
        description="How far a day's last title may run into the next day.",
        json_schema_extra={"group": "week", "kind": "int", "unit": "min"},
    )
    episode_block_minutes: int = Field(
        default=120,
        ge=30,
        le=360,
        description="The most content of one block of episodes of a series.",
        json_schema_extra={"group": "week", "kind": "int", "unit": "min"},
    )
    every_theme_every_day: bool = Field(
        default=True,
        description="Every planned theme must be on air on every day.",
        json_schema_extra={"group": "week", "kind": "bool"},
    )
    agent_retries: int = Field(
        default=1,
        ge=0,
        le=5,
        description="How many times a day is sent back to the agent with its errors before the rule builder takes it.",
        json_schema_extra={"group": "agent", "kind": "int"},
    )
    agent_max_steps: int = Field(
        default=25,
        ge=5,
        le=60,
        description="Tool calls the agent may use for one attempt at a day.",
        json_schema_extra={"group": "agent", "kind": "int"},
    )
    break_default: str = Field(
        default="15/10",
        pattern="^(15/10|20/12)$",
        description="The break rule a film uses unless a daypart has its own.",
        json_schema_extra={
            "group": "breaks",
            "kind": "choice",
            "choices": ["15/10", "20/12"],
        },
    )
    rule_15_10_segment: int = Field(
        default=15,
        ge=5,
        le=60,
        description="Rule 15/10: minutes of film between breaks.",
        json_schema_extra={"group": "breaks", "kind": "int", "unit": "min"},
    )
    rule_15_10_break: int = Field(
        default=10,
        ge=1,
        le=30,
        description="Rule 15/10: minutes of one break.",
        json_schema_extra={"group": "breaks", "kind": "int", "unit": "min"},
    )
    rule_20_12_segment: int = Field(
        default=20,
        ge=5,
        le=60,
        description="Rule 20/12: minutes of film between breaks.",
        json_schema_extra={"group": "breaks", "kind": "int", "unit": "min"},
    )
    rule_20_12_break: int = Field(
        default=12,
        ge=1,
        le=30,
        description="Rule 20/12: minutes of one break.",
        json_schema_extra={"group": "breaks", "kind": "int", "unit": "min"},
    )
    spot_seconds: int = Field(
        default=30,
        ge=5,
        le=120,
        description="Length of one ad spot.",
        json_schema_extra={"group": "breaks", "kind": "int", "unit": "s"},
    )
    dayparts: list = Field(
        default=[
            {"name": "late night", "from": 0, "to": 5, "film": 0.25, "episode": 0.2},
            {"name": "early morning", "from": 5, "to": 9, "film": 0.5, "episode": 0.9},
            {"name": "morning", "from": 9, "to": 12, "film": 0.7, "episode": 1.0},
            {"name": "afternoon", "from": 12, "to": 16, "film": 0.9, "episode": 1.5},
            {"name": "evening", "from": 16, "to": 19, "film": 1.2, "episode": 1.6},
            {"name": "prime time", "from": 19, "to": 23, "film": 2.2, "episode": 1.8},
            {"name": "night", "from": 23, "to": 24, "film": 0.8, "episode": 0.6},
        ],
        description="The dayparts of the day with how much a film and an episode is watched in each (dummy).",
        json_schema_extra={"group": "dayparts", "kind": "list"},
    )
    use_agent: bool = Field(
        default=True,
        description="Let the agent decide. Off: the rules decide alone and no model is called.",
        json_schema_extra={"group": "run", "kind": "bool"},
    )
    only_unclear: bool = Field(
        default=False,
        description="Ask the agent only about a day the rules cannot build validly. Off: the agent plans every day.",
        json_schema_extra={"group": "run", "kind": "bool"},
    )
    keep_saved: bool = Field(
        default=True,
        description="Keep a result already in the run's out folder instead of asking the agent again (it keeps a plan the same from run to run).",
        json_schema_extra={"group": "run", "kind": "bool"},
    )
