"""The settings of this block: each one with its bounds and shipped default, and where it lives in the settings files.

VARIABLES names the file and the path inside it for each setting that reaches the stage code through the run's own copy of the settings
files (see workspace.apply_settings). The run settings (dataset_dir, run_dir, use_agent, keep_saved) are not in a file.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

VARIABLES: dict[str, tuple[str, tuple[str, ...]]] = {
    "channel_language": ("schedule_settings.json", ("channel_language",)),
    "dayparts": ("time_demand.json", ("dayparts",)),
}
DEFAULTS: dict[str, object] = {
    "channel_language": "ta",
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
