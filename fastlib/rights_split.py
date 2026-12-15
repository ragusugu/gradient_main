"""Stage 5: splits the movie list of stage 3 by channel and by rights, for the channels asked for (FC01 by default).

For a channel, the titles of out/theme_movies_stage3.csv that it can carry (channel_rules.py: its language, its state and one
of its genres) are each checked with the contract tool (contract_tool.py). A title is usable when its status is `cleared`.
Writes out/<channel>_theme_movies_stage5.csv: one row for each theme and title, with the rights status, the reason, the
contracts, the rights holder, the states and window of the contracts and the clause that backs the decision.

    python tests/code-test/rights_split.py [--channel FC01 [FC02 ...] | --channel all]
"""

from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
from pathlib import Path

from fastlib.channel_rules import eligible
from fastlib.channels import CHANNEL_HELP, pick
from fastlib.contract_tool import ContractTool
from fastlib.stages import stage_path

HERE = Path(__file__).parent
DATA = HERE.parent / "data" / "out"
COLUMNS = [
    "channel_id", "theme_rank", "theme", "title_id", "title", "kind", "series_id", "year", "genre", "duration_min", "score", "best_theme",
    "status", "usable", "reason", "contract_ids", "rights_holder", "contract_states", "window", "clause_refs", "clause_text",
]  # fmt: skip


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def split_by_rights(
    channel: dict[str, str],
    stage3: list[dict[str, str]],
    names: dict[str, dict[str, str]],
    tool: ContractTool,
) -> list[dict[str, str]]:
    rows = []
    for m in stage3:
        title = names[m["title_id"]]
        if not eligible(channel, title):
            continue
        verdict = tool.check(m["title_id"], channel)
        rows.append({
            "channel_id": channel["channel_id"], "theme_rank": m["theme_rank"], "theme": m["theme"], "title_id": m["title_id"], "title": title["title"],
            "kind": m["kind"], "series_id": m["series_id"], "year": m["year"], "genre": m["genre"], "duration_min": m["duration_min"],
            "score": m["score"], "best_theme": m["best_theme"], "usable": "yes" if verdict["status"] == "cleared" else "no",
        } | verdict)  # fmt: skip
    return rows


def main(
    channels: list[str], src: Path = DATA / "in", out: Path = DATA / "output"
) -> dict[str, list[dict[str, str]]]:
    info = {c["channel_id"]: c for c in read(src / "channel/channels.csv")}
    names = {t["title_id"]: t for t in read(src / "titles_regional.csv")}
    stage3 = read(stage_path(out, "theme_movies_stage3.csv"))
    tool = ContractTool(src / "rights")
    written: dict[str, list[dict[str, str]]] = {}
    for cid in list(info) if channels == ["all"] else channels:
        if cid not in info:
            raise SystemExit(f"unknown channel {cid}")
        rows = split_by_rights(info[cid], stage3, names, tool)
        with (stage_path(out, f"{cid}_theme_movies_stage5.csv")).open(
            "w", encoding="utf-8", newline=""
        ) as f:
            w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
        written[cid] = rows
    return written


def report(cid: str, rows: list[dict[str, str]]) -> None:
    by_theme: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in rows:
        by_theme[r["theme"]].append(r)
    print(
        f"{cid}: {len(rows)} theme-title rows, {len({r['title_id'] for r in rows})} different titles, {sum(r['usable'] == 'yes' for r in rows)} usable rows -> out/{cid}_theme_movies_stage5.csv"
    )
    for theme, rs in by_theme.items():
        hours = sum(float(r["duration_min"]) for r in rs if r["usable"] == "yes") / 60
        counts = Counter(r["status"] for r in rs)
        print(
            f"  {theme:16} {len(rs):4} titles  usable {counts['cleared']:4} ({hours:6.1f} h)  "
            + ", ".join(f"{k} {v}" for k, v in counts.items() if k != "cleared")
        )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    ap.add_argument("--channel", nargs="+", help=CHANNEL_HELP)
    for cid, rows in main(pick(ap.parse_args().channel)).items():
        report(cid, rows)
