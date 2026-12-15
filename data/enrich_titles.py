"""Adds DUMMY theme stories to titles so a channel's short themes reach enough usable hours. Every edit is logged.

For each theme of a channel that has fewer than MIN_HOURS usable hours in out/<channel>_theme_movies_stage5.csv, it picks
more titles the channel can carry (channel_rules.py), whose genre is the same in both title files (stage 3 reads the catalogue genre of titles.csv), that the contract tool clears for the channel, that are in a genre of
both the theme and the channel, and that do not match the theme yet: films first, by title id. It appends one sentence with the
theme's story words to the synopsis of each, in in/titles.csv and in/titles_regional.csv, until the added hours reach the
target. in/titles_edits.csv records the old and the new synopsis of every edit. A title already edited is not edited again.
Run split_movies.py and rights_split.py afterwards to see the effect.

    python tests/code-test/enrich_titles.py [--channel FC01]
"""

from __future__ import annotations

import sys
from pathlib import Path

from blocks.fast_launch_request.stages import stage_path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import argparse
import csv
from collections import defaultdict
from pathlib import Path

from blocks.fast_rights_split.channel_rules import eligible
from blocks.fast_rights_split.contract_tool import ContractTool

HERE = Path(__file__).parent
DATA = HERE.parent / "data" / "out"
MIN_HOURS, TARGET_HOURS, MAX_WORDS = 24, 26, 3


def read(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        return list(reader.fieldnames or []), list(reader)


def write(path: Path, head: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=head, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def sentence(words: list[str]) -> str:
    return f" The story turns on {', '.join(words[:MAX_WORDS])}."


def main(
    channel: str, src: Path = DATA / "in", out: Path = DATA / "output"
) -> list[dict[str, str]]:
    _, channels = read(src / "channel/channels.csv")
    ch = next(c for c in channels if c["channel_id"] == channel)
    _, stage5 = read(stage_path(out, f"{channel}_theme_movies_stage5.csv"))
    _, themes = read(stage_path(out, "theme_filter_stage2.csv"))
    info = {t["theme"]: t for t in themes}
    head_r, regional = read(src / "titles_regional.csv")
    head_t, plain = read(src / "titles.csv")
    pl = {t["title_id"]: t for t in plain}
    tool = ContractTool(src / "rights")
    hours: dict[str, float] = defaultdict(float)
    listed: dict[str, set[str]] = defaultdict(set)
    for r in stage5:
        listed[r["theme"]].add(r["title_id"])
        if r["status"] == "cleared":
            hours[r["theme"]] += float(r["duration_min"]) / 60
    edits_path = src / "titles_edits.csv"
    edits = read(edits_path)[1] if edits_path.exists() else []
    done = {e["title_id"] for e in edits}
    new_edits: list[dict[str, str]] = []
    for theme in sorted(hours, key=lambda t: hours[t]):
        if hours[theme] >= MIN_HOURS or theme not in info:
            continue
        words = [w.strip() for w in info[theme]["story_words"].split(";") if w.strip()]
        genres = set(info[theme]["archive_genres"].split("; ")) & set(
            ch["genres"].split("|")
        )
        pool = sorted(
            (
                t
                for t in regional
                if t["title_id"] not in listed[theme] | done
                and eligible(ch, t)
                and t["genre"] in genres
                and pl[t["title_id"]]["genre"] == t["genre"]
                and tool.check(t["title_id"], ch)["status"] == "cleared"
            ),
            key=lambda t: (t["kind"] != "film", t["title_id"]),
        )
        for t in pool:
            if hours[theme] >= TARGET_HOURS:
                break
            old = t["synopsis"]
            new = old + sentence(words)
            for row in (t, pl.get(t["title_id"])):
                if row is not None:
                    row["synopsis"] = new
            new_edits.append(
                {
                    "title_id": t["title_id"],
                    "theme": theme,
                    "added_words": "; ".join(words[:MAX_WORDS]),
                    "old_synopsis": old,
                    "new_synopsis": new,
                }
            )
            hours[theme] += float(t["duration_min"]) / 60
            done.add(t["title_id"])
    write(src / "titles_regional.csv", head_r, regional)
    write(src / "titles.csv", head_t, plain)
    write(
        edits_path,
        ["title_id", "theme", "added_words", "old_synopsis", "new_synopsis"],
        edits + new_edits,
    )
    return new_edits


if __name__ == "__main__":
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    ap.add_argument("--channel", required=True)
    made = main(ap.parse_args().channel)
    for theme in dict.fromkeys(e["theme"] for e in made):
        print(f"{theme}: {sum(e['theme'] == theme for e in made)} titles edited")
    print(f"{len(made)} synopses edited -> in/titles_edits.csv")
