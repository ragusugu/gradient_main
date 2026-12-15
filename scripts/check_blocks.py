"""The rule that connects every block: a block gets everything as declared inputs and settings, and only a use case connects blocks.

    make check-blocks

R1  every required input of every step is passed, from a step that ran earlier, with that output field and the same type
    (the Studio checks a dragged wire with the same rule: frontend/roizor-studio/src/lib/wiring.ts)
R3  every setting a use case sets exists in the block's manifest and is inside its bounds or choices
R4  a block's code imports no other block and no shared library (only contract/, the standard library and installed packages)
R6  every block folder is used by a use case
Exit code 1 when R1, R3 or R6 fail. R4 is listed too and fails once STRICT_R4 is on (when fastlib is gone).
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

from usecase.run import ROOT, load_block, load_usecase

USE_CASES = ("usecase/usecase.yaml", "usecase/predict.yaml", "usecase/trends.yaml")
STRICT_R4 = True
LIBRARIES = {"fastlib"}  # local shared code a block must not import


def rules_for(path: str) -> tuple[list[str], set[str]]:
    problems, used = [], set()
    usecase = load_usecase(ROOT / path)
    outputs: dict[str, set[str]] = {}
    out_types: dict[str, dict[str, str]] = {}
    for step in usecase.steps:
        if not step.block:
            continue
        used.add(step.block)
        loaded = load_block(ROOT / usecase.blocks_dir, step.block)
        for name, field in loaded.block.input_model.model_fields.items():
            if name not in step.inputs and field.is_required():
                problems.append(
                    f"R1 {path} step {step.id}: required input {name!r} is not passed"
                )
        for name, ref in step.inputs.items():
            if name not in loaded.block.input_model.model_fields:
                problems.append(
                    f"R1 {path} step {step.id}: {name!r} is not an input of {step.block}"
                )
            if isinstance(ref, str) and ref.startswith("$"):
                src, _, fld = ref[1:].partition(".")
                if src not in outputs:
                    problems.append(
                        f"R1 {path} step {step.id}: {ref} points at a step that does not run earlier"
                    )
                elif fld and fld not in outputs[src]:
                    problems.append(
                        f"R1 {path} step {step.id}: {ref}: step {src} has no output {fld!r}"
                    )
                else:
                    want = {i.name: i.type for i in loaded.manifest.inputs}.get(name)
                    got = out_types[src].get(fld)
                    if want and got and want != got:
                        problems.append(
                            f"R1 {path} step {step.id}: {ref} is {got} but input {name!r} takes {want}"
                        )
        for key, value in step.settings.items():
            spec = loaded.manifest.settings.get(key)
            if spec is None:
                problems.append(
                    f"R3 {path} step {step.id}: {key!r} is not a setting of {step.block}"
                )
                continue
            if (
                spec.min is not None
                and isinstance(value, (int, float))
                and not spec.min <= value <= spec.max
            ):
                problems.append(
                    f"R3 {path} step {step.id}: {key}={value} is outside {spec.min} to {spec.max}"
                )
            if spec.choices and value not in spec.choices:
                problems.append(
                    f"R3 {path} step {step.id}: {key}={value!r} is not one of {spec.choices}"
                )
        outputs[step.id] = set(loaded.block.output_model.model_fields)
        out_types[step.id] = {o.name: o.type for o in loaded.manifest.outputs}
    return problems, used


def imports_of(block_dir: Path) -> list[str]:
    found = []
    for f in sorted(block_dir.glob("*.py")):
        if f.name.startswith("test_"):
            continue
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            names = (
                [node.module or ""]
                if isinstance(node, ast.ImportFrom)
                else [a.name for a in node.names]
                if isinstance(node, ast.Import)
                else []
            )
            for n in names:
                top = n.split(".")[0]
                if top in LIBRARIES or (
                    top == "blocks" and n.split(".")[1:2] != [block_dir.name]
                ):
                    found.append(f"{f.name}: {n}")
    return found


def main() -> int:
    problems, used = [], set()
    for path in USE_CASES:
        p, u = rules_for(path)
        problems += p
        used |= u
    folders = {d.name for d in (ROOT / "blocks").iterdir() if (d / "block.py").exists()}
    problems += [
        f"R6 block {name} is not used by any use case"
        for name in sorted(folders - used)
    ]
    r4 = {name: imports_of(ROOT / "blocks" / name) for name in sorted(folders)}
    r4 = {k: v for k, v in r4.items() if v}
    for line in problems:
        print(line)
    print(
        f"R4: {len(r4)} of {len(folders)} blocks import shared or other blocks' code"
        + (":" if r4 else "")
    )
    for name, found in r4.items():
        print(f"    {name}: {', '.join(found[:4])}{' ...' if len(found) > 4 else ''}")
    print(
        f"{len(folders)} blocks, {len(USE_CASES)} use cases: "
        + (
            "every rule holds"
            if not problems and not (STRICT_R4 and r4)
            else f"{len(problems)} problems"
        )
    )
    return 1 if problems or (STRICT_R4 and r4) else 0


if __name__ == "__main__":
    sys.exit(main())
