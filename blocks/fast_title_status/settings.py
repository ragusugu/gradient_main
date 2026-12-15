"""The settings of this block: each one with its bounds and shipped default, and where it lives in the settings files.

VARIABLES names the file and the path inside it for each setting that reaches the stage code through the run's own copy of the settings
files (see workspace.apply_settings). The run settings (dataset_dir, run_dir, use_agent, keep_saved) are not in a file.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

VARIABLES: dict[str, tuple[str, tuple[str, ...]]] = {
    "channel_language": ("schedule_settings.json", ("channel_language",)),
    "poor_share": ("schedule_settings.json", ("poor_share",)),
    "poor_min_airings": ("schedule_settings.json", ("poor_min_airings",)),
    "pause_weeks": ("schedule_settings.json", ("pause_weeks",)),
    "strikes_to_retire": ("schedule_settings.json", ("strikes_to_retire",)),
    "expected_model": ("schedule_settings.json", ("expected_model",)),
}
DEFAULTS: dict[str, object] = {
    "channel_language": "ta",
    "poor_share": 0.4,
    "poor_min_airings": 3,
    "pause_weeks": 3,
    "strikes_to_retire": 2,
    "expected_model": "ml",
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
    poor_share: float = Field(
        default=0.4,
        ge=0.05,
        le=1,
        description="A title is poor when its airings got less than this share of the viewing hours expected.",
        json_schema_extra={"group": "ladder", "kind": "float"},
    )
    poor_min_airings: int = Field(
        default=3,
        ge=1,
        le=10,
        description="Airings judged together, and needed before a title can be called poor.",
        json_schema_extra={"group": "ladder", "kind": "int"},
    )
    pause_weeks: int = Field(
        default=3,
        ge=1,
        le=12,
        description="Weeks a poor title rests before another try.",
        json_schema_extra={"group": "ladder", "kind": "int", "unit": "weeks"},
    )
    strikes_to_retire: int = Field(
        default=2,
        ge=1,
        le=5,
        description="Poor results after which a title is retired for good.",
        json_schema_extra={"group": "ladder", "kind": "int"},
    )
    expected_model: str = Field(
        default="ml",
        pattern="^(ml|median)$",
        description="How expected viewing hours are found: ml (a regression on the history) or median.",
        json_schema_extra={
            "group": "ladder",
            "kind": "choice",
            "choices": ["ml", "median"],
        },
    )
