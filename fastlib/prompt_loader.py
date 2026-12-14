"""Loads an agent prompt from prompts/<name>.md and fills its {{placeholders}}.

Every agent has its own markdown file in prompts/, so the instructions can be read and changed without touching code.
"""

from __future__ import annotations

import re
from pathlib import Path

PROMPTS = Path(__file__).resolve().parents[1] / "prompts"


def fill_prompt(text: str, name: str = "prompt", **values: str) -> str:
    """A prompt text with each {{key}} replaced; a placeholder with no value is an error."""
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    missing = sorted(set(re.findall(r"\{\{(\w+)\}\}", text)))
    if missing:
        raise KeyError(f"prompt {name} needs: {', '.join(missing)}")
    return text.strip()


def load_prompt(name: str, **values: str) -> str:
    """The text of prompts/<name>.md with each {{key}} replaced; a placeholder with no value is an error."""
    return fill_prompt(
        (PROMPTS / f"{name}.md").read_text(encoding="utf-8"), name, **values
    )
