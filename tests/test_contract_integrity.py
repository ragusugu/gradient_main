"""The supplied contract must remain identical to the recorded starter snapshot."""

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_contract_matches_starter_inventory() -> None:
    baseline = json.loads(
        (ROOT / "tests/fixtures/contract_sha256.json").read_text(encoding="utf-8")
    )
    actual = {
        p.relative_to(ROOT).as_posix(): hashlib.sha256(
            p.read_bytes().replace(b"\r\n", b"\n")
        ).hexdigest()
        for p in (ROOT / "contract").rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
    }
    assert actual == baseline["files"], (
        "contract/ differs from the supplied starter; put extensions outside contract/"
    )
