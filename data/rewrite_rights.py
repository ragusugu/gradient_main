"""Rewrites the DUMMY rights in in/rights/ so a channel's short themes get enough cleared titles. Every change is logged.

Only date cases are rewritten: a contract whose licence window `ended` before the launch week, or `later` starts after it. A
contract that is OTT-only, limited to another language, missing a date or in conflict is left as it is. For each such contract
behind a blocked title of a theme with fewer than MIN_HOURS usable hours (out/<channel>_theme_movies_stage5.csv):
  contract_scope.csv   the window now covers the launch week (an ended contract gets a new end, a later one a new start),
                       the case becomes `clear`, and the note and the `rewritten` column say it was rewritten
  contracts/C####.md   the dates in clause 1.1 are changed, in the same style as the text
  rights_decisions.csv every title of that contract that was blocked only by this contract becomes cleared (`rewritten` = yes)
in/rights/rewrite_log.csv records each change with the old and new value, so it can be undone.

    python tests/code-test/rewrite_rights.py [--channel FC01]
"""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from datetime import date
from pathlib import Path

from blocks.fast_launch_request.stages import stage_path

HERE = Path(__file__).parent
DATA = HERE.parent / "data" / "out"
MIN_HOURS = 24
NEW_START, NEW_END = (
    "2025-12-01",
    "2027-12-31",
)  # covers the launch week of 13 to 19 December 2026
DATE_CASES = {"ended": "window_end", "later": "window_start"}
CLEARED_REASON = "a FAST grant covers the territory and every launch-week day"
MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]


def read(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        return list(reader.fieldnames or []), list(reader)


def write(path: Path, head: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=head, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def long_date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} {MONTHS[d.month - 1]} {d.year}"


def restyle(text: str, old: str, new: str) -> str:
    """Replaces the ISO date `old` by `new` in `text`, whichever way the text writes it ("2026-06-04" or "4 June 2026")."""
    return text.replace(old, new).replace(long_date(old), long_date(new))


def short_themes(stage5: list[dict[str, str]]) -> set[str]:
    """Themes whose cleared titles last fewer than MIN_HOURS hours."""
    hours: dict[str, float] = defaultdict(float)
    for r in stage5:
        if r["status"] == "cleared":
            hours[r["theme"]] += float(r["duration_min"]) / 60
    return {t for t in {r["theme"] for r in stage5} if hours[t] < MIN_HOURS}


def main(
    channel: str, src: Path = DATA / "in/rights", out: Path = DATA / "output"
) -> list[dict[str, str]]:
    _, stage5 = read(stage_path(out, f"{channel}_theme_movies_stage5.csv"))
    scope_head, scope = read(src / "contract_scope.csv")
    dec_head, decisions = read(src / "rights_decisions.csv")
    by_id = {c["contract_id"]: c for c in scope}
    wanted = short_themes(stage5)
    fix = {
        c
        for r in stage5
        if r["theme"] in wanted and r["status"] != "cleared"
        for c in r["contract_ids"].split("|")
        if c in by_id and by_id[c]["case"] in DATE_CASES
    }
    log: list[dict[str, str]] = []

    def note(kind: str, ident: str, field: str, old: str, new: str, why: str) -> None:
        log.append(
            {
                "kind": kind,
                "id": ident,
                "field": field,
                "old": old,
                "new": new,
                "why": why,
            }
        )

    for cid in sorted(fix):
        c = by_id[cid]
        field = DATE_CASES[c["case"]]
        old, new = c[field], NEW_END if field == "window_end" else NEW_START
        why = f"{c['case']} contract: its window did not cover the launch week"
        path = src / "contracts" / f"{cid}.md"
        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()
        i = next(k for k, line in enumerate(lines) if line.startswith("§1.1 "))
        note("contract text", cid, "§1.1", lines[i], restyle(lines[i], old, new), why)
        lines[i] = restyle(lines[i], old, new)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        note("contract", cid, field, old, new, why)
        note("contract", cid, "case", c["case"], "clear", why)
        c[field], c["case"], c["note"] = (
            new,
            "clear",
            f"rewritten (was {c['case']}): {c['note']}",
        )
        c["rewritten"] = "yes"
    for d in decisions:
        d.setdefault("rewritten", "")
        refs = {r.split(" ")[0] for r in d["clause_refs"].split("|") if r}
        if refs and refs <= fix and d["rights"] != "cleared":
            note(
                "decision",
                d["title_id"],
                "rights",
                d["rights"],
                "cleared",
                f"its only contract {', '.join(sorted(refs))} was rewritten",
            )
            d["rights"], d["reason"], d["rewritten"] = "cleared", CLEARED_REASON, "yes"
    for c in scope:
        c.setdefault("rewritten", "")
    write(
        src / "contract_scope.csv",
        scope_head + (["rewritten"] if "rewritten" not in scope_head else []),
        scope,
    )
    write(
        src / "rights_decisions.csv",
        dec_head + (["rewritten"] if "rewritten" not in dec_head else []),
        decisions,
    )
    log_path = src / "rewrite_log.csv"
    old_log = read(log_path)[1] if log_path.exists() else []
    write(log_path, ["kind", "id", "field", "old", "new", "why"], old_log + log)
    return log


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    ap.add_argument("--channel", required=True)
    changes = main(ap.parse_args().channel)
    print(
        f"{sum(c['kind'] == 'contract text' for c in changes)} contracts rewritten, {sum(c['kind'] == 'decision' for c in changes)} titles now cleared -> in/rights/rewrite_log.csv"
    )
