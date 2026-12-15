"""Where a stage file lives inside a workspace's output folder: output/<stage folder>/<file>.

A file name says its stage (`FC01_schedule_stage6.csv` is stage 6), so one function gives the folder for every reader and writer.
Stages 1 and 2 (the theme filter) share a folder with history.csv.
"""

from __future__ import annotations

import re
from pathlib import Path

STAGE_FOLDERS = {
    1: "stage1_themes",
    2: "stage1_themes",
    3: "stage3_movies",
    4: "stage4_slots",
    5: "stage5_rights",
    6: "stage6_schedule",
    7: "stage7_ads",
}


def stage_path(out: Path, name: str) -> Path:
    """`out` is a workspace's output folder; the folder of the file's stage is made when it is not there yet."""
    m = re.search(r"_stage(\d)", name)
    folder = STAGE_FOLDERS[int(m.group(1))] if m else "stage1_themes"
    if not m and name != "history.csv":
        raise ValueError(f"{name} is not a stage file")
    path = out / folder / name
    path.parent.mkdir(parents=True, exist_ok=True)
    return path
