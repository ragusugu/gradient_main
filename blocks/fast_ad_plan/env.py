"""The model settings of the repo's .env file, read without touching the process environment."""

from __future__ import annotations

from pathlib import Path


def load_env(path: Path) -> dict[str, str]:
    """KEY=value lines of a .env file, without touching the process environment."""
    env: dict[str, str] = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, _, value = line.partition("=")
                env[key.strip()] = value.strip().strip("'\"")
    return env
