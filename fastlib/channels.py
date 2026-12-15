"""Which channels a run is for. Every entry point uses `pick`, so no script names a channel.

  pick(None)             the channels whose language is `channel_language` in in/schedule_settings.json (Tamil, "ta", by default)
  pick(["all"])          every channel of in/channel/channels.csv
  pick(["FC01", "FC03"]) exactly these (an id that is not in channels.csv is an error)
To work on another language, change `channel_language` (te, ml, kn) in in/schedule_settings.json.
"""

from __future__ import annotations

import csv
from pathlib import Path

from fastlib.paths import setting_file
from fastlib.schedule_settings import load_settings

HERE = Path(__file__).parent
DATA = HERE.parent / "data" / "out"
CHANNEL_HELP = "channel ids, or all (default: the channels of channel_language in in/schedule_settings.json)"


def pick(names: list[str] | None = None, src: Path = DATA / "in") -> list[str]:
    with (src / "channel/channels.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    ids = [r["channel_id"] for r in rows]
    if not names:
        language = load_settings(setting_file(src, "schedule_settings.json"))[
            "channel_language"
        ]
        found = [r["channel_id"] for r in rows if r["language"] == language]
        if not found:
            raise KeyError(f"no channel has language {language!r} (channel_language)")
        return found
    if names == ["all"]:
        return ids
    unknown = [n for n in names if n not in ids]
    if unknown:
        raise KeyError(f"unknown channel(s): {', '.join(unknown)}")
    return names
