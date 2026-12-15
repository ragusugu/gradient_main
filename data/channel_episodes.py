"""Adds the episode counterpart of the movie details to in/channel/channels.csv.

channels.csv has latest_movie, latest_movie_year and latest_movie_hours. This adds, right after them:
  latest_episode         the channel's newest episode by release year (a tie goes to the higher title id), as "Show Ep N"
  latest_episode_year    its release year
  latest_episode_hours   its viewing hours in the channel's `month`, the same month latest_movie_hours uses
A channel that carries no episode (only films) has these three blank. Safe to run twice: the columns are rewritten.

    python tests/code-test/channel_episodes.py
"""

from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path

from blocks.fast_rights_split.channel_rules import eligible

HERE = Path(__file__).parent
DATA = HERE.parent / "data" / "out"
NEW = ["latest_episode", "latest_episode_year", "latest_episode_hours"]
AFTER = "latest_movie_hours"


def read(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def latest_episode(
    titles: list[dict[str, str]], hours: dict[str, float]
) -> tuple[str, str, float] | None:
    """The newest episode among `titles` (name, year, hours), or None when there is no episode."""
    episodes = [t for t in titles if t["kind"] == "episode"]
    if not episodes:
        return None
    e = max(episodes, key=lambda t: (int(t["release_year"]), t["title_id"]))
    return e["title"], e["release_year"], round(hours.get(e["title_id"], 0.0), 1)


def main(src: Path = DATA / "in") -> list[dict[str, str]]:
    channels = read(src / "channel/channels.csv")
    catalogue = {t["title_id"]: t for t in read(src / "titles_regional.csv")}
    carried = {
        c["channel_id"]: [t for t in catalogue.values() if eligible(c, t)]
        for c in channels
    }
    viewing: dict[str, dict[str, float]] = defaultdict(dict)  # month -> title -> hours
    for r in read(src / "viewing_monthly.csv"):
        viewing[r["month"]][r["title_id"]] = float(r["viewing_hours"])
    for ch in channels:
        found = latest_episode(carried[ch["channel_id"]], viewing[ch["month"]])
        ch.update(zip(NEW, found if found else ("", "", ""), strict=True))
    head = [h for h in channels[0] if h not in NEW]
    at = head.index(AFTER) + 1
    head[at:at] = NEW
    with (src / "channel/channels.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=head, lineterminator="\n")
        w.writeheader()
        w.writerows(channels)
    return channels


if __name__ == "__main__":
    for c in main():
        print(
            f"{c['channel_id']} {c['name']:26} movie {c['latest_movie']:22} {c['latest_movie_year']}  episode {c['latest_episode'] or '-':26} {c['latest_episode_year']:>4} {c['latest_episode_hours']:>8}"
        )
