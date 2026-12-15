"""The settings of this block: each one with its bounds and shipped default, and where it lives in the settings files.

VARIABLES names the file and the path inside it for each setting that reaches the stage code through the run's own copy of the settings
files (see workspace.apply_settings). The run settings (dataset_dir, run_dir, use_agent, keep_saved) are not in a file.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

VARIABLES: dict[str, tuple[str, tuple[str, ...]]] = {
    "channel_language": ("schedule_settings.json", ("channel_language",))
}
DEFAULTS: dict[str, object] = {"channel_language": "ta"}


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
