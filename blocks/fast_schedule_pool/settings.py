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
    "event_lookahead_weeks": ("schedule_settings.json", ("event_lookahead_weeks",)),
    "event_near_days": ("schedule_settings.json", ("event_near_days",)),
    "event_lead_days": ("schedule_settings.json", ("event_lead_days",)),
    "break_default": ("break_rules.json", ("default",)),
    "rule_15_10_segment": ("break_rules.json", ("rules", "15/10", "segment_minutes")),
    "rule_15_10_break": ("break_rules.json", ("rules", "15/10", "break_minutes")),
    "rule_20_12_segment": ("break_rules.json", ("rules", "20/12", "segment_minutes")),
    "rule_20_12_break": ("break_rules.json", ("rules", "20/12", "break_minutes")),
    "spot_seconds": ("break_rules.json", ("ad", "spot_seconds")),
}
DEFAULTS: dict[str, object] = {
    "channel_language": "ta",
    "plan_themes": 4,
    "min_theme_share_percent": 10,
    "event_lookahead_weeks": 12,
    "event_near_days": 14,
    "event_lead_days": 3,
    "break_default": "15/10",
    "rule_15_10_segment": 15,
    "rule_15_10_break": 10,
    "rule_20_12_segment": 20,
    "rule_20_12_break": 12,
    "spot_seconds": 30,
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
    event_lookahead_weeks: int = Field(
        default=12,
        ge=1,
        le=52,
        description="How many weeks ahead festivals and other events are looked for.",
        json_schema_extra={"group": "events", "kind": "int", "unit": "weeks"},
    )
    event_near_days: int = Field(
        default=14,
        ge=0,
        le=120,
        description="An event starting within this many days of the launch week makes its theme source 'event'; later ones 'predict'.",
        json_schema_extra={"group": "events", "kind": "int", "unit": "days"},
    )
    event_lead_days: int = Field(
        default=3,
        ge=0,
        le=30,
        description="Days before an event that its theme is already live.",
        json_schema_extra={"group": "events", "kind": "int", "unit": "days"},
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
