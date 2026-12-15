"""data/generate_in.py: the same seed gives the committed tables, another seed gives other tables."""

from __future__ import annotations

from pathlib import Path

from data.generate_in import ROOT, build, differences, read


def test_seed_42_gives_the_committed_tables_byte_for_byte(tmp_path: Path) -> None:
    committed = ROOT / "data/out/in"
    build(42, "2026-12-06", tmp_path, committed)
    assert differences(tmp_path, committed) == []


def test_another_seed_gives_other_tables_with_no_edit_carried_over(
    tmp_path: Path,
) -> None:
    build(7, "2026-12-06", tmp_path, ROOT / "data/out/in")
    assert (
        not (tmp_path / "titles_edits.csv").exists()
        and not (tmp_path / "rights/rewrite_log.csv").exists()
    )
    committed = {
        r["title_id"]: r["synopsis"] for r in read(ROOT / "data/out/in/titles.csv")[1]
    }
    other = {r["title_id"]: r["synopsis"] for r in read(tmp_path / "titles.csv")[1]}
    assert other != committed and len(other) > 1000
    assert {r["rights"] for r in read(tmp_path / "rights/rights_decisions.csv")[1]} == {
        "cleared",
        "not_cleared",
        "unclear",
    }
