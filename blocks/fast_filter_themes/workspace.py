"""A run's workspace and the input and output every FAST block shares.

A run has one folder (`runs/fast/<run>/`) with its own copy of the input (`in/`, with the settings files and the run's settings written
into them) and its results (`output/`). The first block makes the folder from a dataset; each later block gets its path from the block
before. This file is the same in every FAST block folder (a check makes sure the copies do not drift).
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from .channels import pick  # noqa: F401
from .paths import SETTING_FILES, SETTINGS_DIR, setting_file
from .stages import stage_path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "out"
RUNS = ROOT / "runs"


class FastIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workspace: str = ""


class FastPromptIn(FastIn):
    """The input of a block that asks an agent: the prompt texts of the load_prompts block."""

    prompts: dict[str, str] = {}


class FastOut(BaseModel):
    workspace: str
    channels: list[str]
    summary: str
    files: list[str]


def _inside(path: Path, current: bool = True) -> Path:
    """The path of a workspace: a folder under runs/, or (when `current`) the current data folder data/out itself."""
    p = path.resolve()
    if not (RUNS in p.parents or (current and p == DATA)):
        raise ValueError(
            f"{path} is not a workspace: use a folder under runs/ or data/out"
        )
    return p


def new_workspace(run_dir: str, dataset_dir: str = "data/out/in") -> Path:
    """A run folder with a copy of the dataset and of the settings as its in/ and an empty output/ (an existing run folder is left as it is)."""
    run = _inside(ROOT / run_dir, current=False)
    if not (run / "in").exists():
        source = (ROOT / dataset_dir).resolve()
        if ROOT not in source.parents:
            raise ValueError(f"{dataset_dir} is outside the repository")
        shutil.copytree(source, run / "in")
        for name in (
            SETTING_FILES
        ):  # the run's own copy of the settings: a change in it changes only this run
            shutil.copy2(SETTINGS_DIR / name, run / "in" / name)
    (run / "output").mkdir(parents=True, exist_ok=True)
    return run


def _get(doc: Any, path: tuple[str, ...]) -> Any:
    for key in path:
        doc = doc[key]
    return doc


def apply_settings(
    run: Path,
    values: dict[str, Any],
    variables: dict[str, tuple[str, tuple[str, ...]]],
    defaults: dict[str, Any],
) -> None:
    """Writes the values changed from the shipped default into the run's own copy of the settings files.

    Only a changed value is written: a later block's untouched default must not undo an earlier block's choice."""
    in_dir = run / "in"
    changed = {k: v for k, v in values.items() if k in defaults and v != defaults[k]}
    unchanged_files: dict[str, dict] = {}
    docs: dict[str, dict] = {}
    for name, value in changed.items():
        file, path = variables[name]
        if file not in unchanged_files:
            unchanged_files[file] = json.loads(
                setting_file(in_dir, file).read_text(encoding="utf-8")
            )
        now = _get(unchanged_files[file], path)
        if (
            name == "tier_prices"
        ):  # shown as {gold: 300, ...}; in the file each tier is {"price": n}
            now = {t: now[t]["price"] for t in now}
        if now == value:
            continue
        doc = docs.setdefault(
            file, json.loads(setting_file(in_dir, file).read_text(encoding="utf-8"))
        )
        node = _get(doc, path[:-1]) if len(path) > 1 else doc
        if name == "tier_prices":
            for t in value:
                node[path[-1]][t]["price"] = value[t]
        else:
            node[path[-1]] = value
    for file, doc in docs.items():
        (in_dir / file).write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


def open_workspace(
    inputs: FastIn,
    s: BaseModel,
    variables: dict[str, tuple[str, tuple[str, ...]]],
    defaults: dict[str, Any],
) -> Path:
    """The run's folder, made from the dataset when it does not exist yet, with the run's settings written into its settings files."""
    values = s.model_dump()
    if inputs.workspace:
        run = _inside(ROOT / inputs.workspace)
    else:
        run = new_workspace(values["run_dir"], values["dataset_dir"])
    if not (run / "in").exists():
        raise FileNotFoundError(f"no input in {run}")
    apply_settings(run, values, variables, defaults)
    return run


def week_saved(out: Path, cid: str) -> bool:
    return (stage_path(out, f"{cid}_schedule_stage6.csv")).exists()


def week_valid(out: Path, cid: str) -> bool:
    p = stage_path(out, f"{cid}_schedule_summary_stage6.json")
    if not p.exists():
        return False
    d = json.loads(p.read_text(encoding="utf-8"))
    return bool(d["all_days_ok"] and d["week_check"]["ok"])
