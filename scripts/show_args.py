"""Shows every argument each step of a use case passes to its block, without running it.

    make args                              # the three pipelines
    uv run python -m scripts.show_args usecase/usecase.yaml

For each step: the inputs (where each comes from, its type, required or not), the settings it runs with (the yaml's value, else the
manifest's default, with the bounds), and the outputs (and which later step uses each).
"""

from __future__ import annotations

import sys
from pathlib import Path

from usecase.run import ROOT, load_block, load_usecase

DEFAULT_FILES = ("usecase/usecase.yaml", "usecase/predict.yaml", "usecase/trends.yaml")


def users_of(steps: list, index: int, field: str) -> list[str]:
    ref = f"${steps[index].id}.{field}"
    return [
        s.id for s in steps[index + 1 :] if any(v == ref for v in s.inputs.values())
    ]


def show(path: Path) -> None:
    usecase = load_usecase(path)
    print(f"\n{usecase.name}  ({path})")
    for i, step in enumerate(usecase.steps):
        if not step.block:
            print(f"\n[{i + 1}] {step.id}  approval: {step.message}")
            continue
        loaded = load_block(ROOT / usecase.blocks_dir, step.block)
        m, model = loaded.manifest, loaded.block.input_model
        flag = "  NEEDS APPROVAL" if m.needs_approval else ""
        print(f"\n[{i + 1}] {step.id}  block {step.block}{flag}")
        for name, field in model.model_fields.items():
            source = step.inputs.get(name)
            how = (
                source
                if source is not None
                else ("(not passed)" if field.is_required() else "(default)")
            )
            print(
                f"      input    {name:<14} <- {how:<28} {'required' if field.is_required() else 'optional'}"
            )
        for name, spec in m.settings.items():
            value = step.settings.get(name, spec.default)
            where = "yaml" if name in step.settings else "default"
            bounds = (
                f", {spec.min} to {spec.max}"
                if spec.min is not None
                else (f", one of {spec.choices}" if spec.choices else "")
            )
            print(f"      setting  {name:<26} = {value!r} ({where}{bounds})")
        for name in loaded.block.output_model.model_fields:
            used = users_of(usecase.steps, i, name)
            print(
                f"      output   {name:<14} -> {', '.join(used) if used else '(not used by a later step)'}"
            )
        if m.writes:
            print(f"      writes   {'; '.join(m.writes)}")


if __name__ == "__main__":
    for f in sys.argv[1:] or DEFAULT_FILES:
        show(ROOT / f)
