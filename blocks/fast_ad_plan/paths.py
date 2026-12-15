"""Where the settings and rules (the six JSON files) live: data/out/settings/.

A run copies them into its own in/ folder when it starts, so a run's settings change only that run. A function that is given the
current data folder (data/out/in), which has no copy, reads the shared file instead.
"""

from __future__ import annotations

from pathlib import Path

SETTINGS_DIR = Path(__file__).resolve().parents[2] / "data" / "out" / "settings"
SETTING_FILES = (
    "schedule_settings.json",
    "break_rules.json",
    "ad_demand.json",
    "ad_tiers.json",
    "time_demand.json",
    "drop_categories.json",
)


def setting_file(src: Path, name: str) -> Path:
    """The run's own copy of a settings file in `src`, else the shared one."""
    own = src / name
    return own if own.exists() else SETTINGS_DIR / name
