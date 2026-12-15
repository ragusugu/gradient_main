"""The settings of this block: each one with its bounds and shipped default, and where it lives in the settings files.

VARIABLES names the file and the path inside it for each setting that reaches the stage code through the run's own copy of the settings
files (see workspace.apply_settings). The run settings (dataset_dir, run_dir, use_agent, keep_saved) are not in a file.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

VARIABLES: dict[str, tuple[str, tuple[str, ...]]] = {
    "channel_language": ("schedule_settings.json", ("channel_language",)),
    "event_lookahead_weeks": ("schedule_settings.json", ("event_lookahead_weeks",)),
    "event_near_days": ("schedule_settings.json", ("event_near_days",)),
    "event_lead_days": ("schedule_settings.json", ("event_lead_days",)),
}
DEFAULTS: dict[str, object] = {
    "channel_language": "ta",
    "event_lookahead_weeks": 12,
    "event_near_days": 14,
    "event_lead_days": 3,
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
    dataset_dir: str = Field(
        default="data/out/in",
        description="The input dataset folder copied into the run (first block only).",
        json_schema_extra={"group": "run", "kind": "text"},
    )
    run_dir: str = Field(
        default="runs/fast/run",
        description="The run's workspace folder, under runs/ (first block only).",
        json_schema_extra={"group": "run", "kind": "text"},
    )
    use_agent: bool = Field(
        default=True,
        description="Let the agent decide. Off: the rules decide alone and no model is called.",
        json_schema_extra={"group": "run", "kind": "bool"},
    )
    keep_saved: bool = Field(
        default=True,
        description="Keep a result already in the run's out folder instead of asking the agent again (it keeps a plan the same from run to run).",
        json_schema_extra={"group": "run", "kind": "bool"},
    )
