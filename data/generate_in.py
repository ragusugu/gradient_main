"""Builds the archive tables of data/out/in from a seed: titles, regional titles, viewing hours, contracts and the rights.

    uv run python data/generate_in.py                        # writes data/out/in (the same seed gives the same files)
    uv run python data/generate_in.py --out /tmp/in --check  # builds somewhere else and says how it differs from data/out/in

Steps: regional.py invents the Indian films and dramas with their contracts; regional_canon.py turns those lists into the tables;
rights_decisions.csv is the contract oracle's label for every title (cleared, not_cleared or unclear, with the clauses).

Two things are not made from the seed and are carried over from the folder that is already there:
  - the two edit logs (titles_edits.csv, rights/rewrite_log.csv): the synopsis and contract rewrites that data/enrich_titles.py and
    data/rewrite_rights.py made so that short themes get enough hours. They are replayed on the new tables, so the result keeps those edits;
  - the `live` part of meta.json (the trend collection it was made with), and the `cast` and `director` columns of titles.csv (the trend
    actors credited in the cast of some titles, and eight directors, were put in by hand).
Not made here: channel/ (channels.csv, telecast history), which the FAST pipeline's own results and data/channel_*.py produce.
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from data.rewrite_rights import CLEARED_REASON  # noqa: E402

REASONS = {
    "cleared": "a FAST grant covers the territory and every launch-week day",
    "not_cleared": "no contract grants FAST for every launch-week day",
    "conflict": "exclusive FAST grants from different rights holders conflict",
    "unclear": "conditional, missing-date or ambiguous grant (U1/U2/U4)",
}
DECISION_COLUMNS = [
    "title_id",
    "territory",
    "rights",
    "clause_refs",
    "reason",
    "rewritten",
]
LIVE = "live"


def read(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(encoding="utf-8", newline="") as f:
        r = csv.DictReader(f)
        return list(r.fieldnames or []), list(r)


def write(path: Path, head: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=head, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def decisions(key: dict) -> list[dict[str, str]]:
    """One row for each title: the oracle's label and the clauses behind it."""
    rows = []
    for r in key["records"]["rights"]:
        label = r["expected_rights"]
        reason = REASONS["conflict" if "conflict" in r["tags"] else label]
        rows.append({"title_id": r["title_id"], "territory": r["territory"], "rights": label, "clause_refs": "|".join(r["clause_refs"]), "reason": reason, "rewritten": ""})  # fmt: skip
    return rows


def replay_titles(out: Path, edits: list[dict[str, str]]) -> None:
    """The synopsis edits of titles_edits.csv, made again on titles.csv and titles_regional.csv (both carry the synopsis)."""
    for name in ("titles.csv", "titles_regional.csv"):
        head, rows = read(out / name)
        by_id = {r["title_id"]: r for r in rows}
        for e in edits:
            if by_id[e["title_id"]]["synopsis"] == e["old_synopsis"]:
                by_id[e["title_id"]]["synopsis"] = e["new_synopsis"]
        write(out / name, head, rows)


def replay_rights(rights: Path, log: list[dict[str, str]]) -> None:
    """The contract and decision rewrites of rewrite_log.csv, made again on the new rights tables."""
    head, scope = read(rights / "contract_scope.csv")
    dec_head, dec = read(rights / "rights_decisions.csv")
    by_contract = {c["contract_id"]: c for c in scope}
    by_title = {d["title_id"]: d for d in dec}
    was: dict[str, str] = {}
    for e in log:
        if e["kind"] == "contract" and e["field"] == "case":
            was[e["id"]] = e["old"]
    for e in log:
        if e["kind"] == "contract text":
            path = rights / "contracts" / f"{e['id']}.md"
            text = path.read_text(encoding="utf-8")
            assert e["old"] in text, (
                f"{e['id']}: the clause to rewrite is not in the new contract"
            )
            path.write_text(text.replace(e["old"], e["new"], 1), encoding="utf-8")
        elif e["kind"] == "contract":
            c = by_contract[e["id"]]
            c[e["field"]] = e["new"]
            if e["field"] == "case":
                c["note"] = f"rewritten (was {was[e['id']]}): {c['note']}"
                c["rewritten"] = "yes"
        elif e["kind"] == "decision":
            d = by_title[e["id"]]
            d["rights"], d["reason"], d["rewritten"] = "cleared", CLEARED_REASON, "yes"
    for c in scope:
        c.setdefault("rewritten", "")
    write(
        rights / "contract_scope.csv",
        head + (["rewritten"] if "rewritten" not in head else []),
        scope,
    )
    write(rights / "rights_decisions.csv", dec_head, dec)


def build(seed: int, as_of: str, out: Path, previous: Path) -> None:
    """Writes the tables into `out`. `previous` is the folder whose edit logs, cast, director column and live meta are carried over,
    but only when it was made with the same seed: the edits name that seed's titles and contracts."""
    old_meta = previous / "meta.json"
    if not (
        old_meta.exists()
        and json.loads(old_meta.read_text(encoding="utf-8")).get("seed") == seed
    ):
        previous = Path("/nonexistent")
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        python = sys.executable
        subprocess.run([python, str(HERE / "regional.py"), "--seed", str(seed), "--out", str(stage / "regional"), "--as-of", as_of], check=True, capture_output=True)  # fmt: skip
        subprocess.run([python, str(HERE / "regional_canon.py"), "--lists", str(stage / "regional"), "--out", str(stage), "--seed", str(seed)], check=True, capture_output=True)  # fmt: skip
        made = stage / "constant"
        rights = out / "rights"
        (rights / "contracts").mkdir(parents=True, exist_ok=True)
        for name in ("titles_regional.csv", "viewing_monthly.csv"):
            shutil.copyfile(made / name, out / name)
        for name in (
            "title_contracts.csv",
            "title_rights_scope.csv",
            "contract_scope.csv",
        ):
            shutil.copyfile(made / name, rights / name)
        for f in sorted((made / "contracts").glob("C*.md")):
            shutil.copyfile(f, rights / "contracts" / f.name)
        head, titles = read(made / "titles.csv")
        kept = (
            {r["title_id"]: r for r in read(previous / "titles.csv")[1]}
            if (previous / "titles.csv").exists()
            else {}
        )
        rows = [
            {
                **r,
                "cast": kept.get(r["title_id"], r)["cast"],
                "director": kept.get(r["title_id"], {}).get("director", ""),
            }
            for r in titles
        ]
        write(out / "titles.csv", head + ["director"], rows)
        write(rights / "rights_decisions.csv", DECISION_COLUMNS, decisions(json.loads((made / "_key/answer_key.json").read_text(encoding="utf-8"))))  # fmt: skip
        meta = json.loads((stage / "meta.json").read_text(encoding="utf-8"))
        if (
            old_meta.exists()
            and previous.exists()
            and LIVE in json.loads(old_meta.read_text(encoding="utf-8"))
        ):
            meta[LIVE] = json.loads(old_meta.read_text(encoding="utf-8"))[LIVE]
        (out / "meta.json").write_text(
            json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    for log, path in (("titles_edits.csv", out), ("rewrite_log.csv", rights)):
        if (previous / ("rights" if log == "rewrite_log.csv" else "") / log).exists():
            shutil.copyfile(
                previous / ("rights" if log == "rewrite_log.csv" else "") / log,
                path / log,
            )
    if (out / "titles_edits.csv").exists():
        replay_titles(out, read(out / "titles_edits.csv")[1])
    if (rights / "rewrite_log.csv").exists():
        replay_rights(rights, read(rights / "rewrite_log.csv")[1])
    else:  # no rewrites: the decisions still carry the `rewritten` column
        head, scope = read(rights / "contract_scope.csv")
        write(
            rights / "contract_scope.csv",
            head + ["rewritten"],
            [{**c, "rewritten": ""} for c in scope],
        )


GENERATED = ["titles.csv", "titles_regional.csv", "viewing_monthly.csv", "meta.json", "rights/title_contracts.csv", "rights/title_rights_scope.csv", "rights/contract_scope.csv", "rights/rights_decisions.csv"]  # fmt: skip


def differences(new: Path, old: Path) -> list[str]:
    """The generated files (and contract texts) of `new` that are not byte for byte the same as in `old`."""
    names = GENERATED + [
        f"rights/contracts/{p.name}"
        for p in sorted((new / "rights/contracts").glob("C*.md"))
    ]
    return [
        n
        for n in names
        if not (old / n).exists() or (new / n).read_bytes() != (old / n).read_bytes()
    ]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument(
        "--as-of",
        default=None,
        help="default: the as_of_date of the folder already there (else 2026-12-06)",
    )
    ap.add_argument("--out", type=Path, default=ROOT / "data/out/in")
    ap.add_argument(
        "--check",
        action="store_true",
        help="say which files differ from data/out/in (exit 1 if any)",
    )
    a = ap.parse_args()
    committed = ROOT / "data/out/in"
    as_of = a.as_of or (
        json.loads((committed / "meta.json").read_text())["as_of_date"]
        if (committed / "meta.json").exists()
        else "2026-12-06"
    )
    if a.out.resolve() == committed.resolve():
        with (
            tempfile.TemporaryDirectory() as keep
        ):  # the old files are the source of the logs while the new ones are being written
            shutil.copytree(committed, Path(keep) / "in")
            build(a.seed, as_of, a.out, Path(keep) / "in")
    else:
        build(a.seed, as_of, a.out, committed)
    print(f"wrote {a.out}")
    if a.check:
        diff = differences(a.out, committed)
        print(
            "same as data/out/in"
            if not diff
            else f"{len(diff)} files differ: {', '.join(diff[:8])}"
        )
        sys.exit(1 if diff else 0)
