"""Splits the archive titles (movies and episodes) among the themes that passed the filter, and saves the split.

It reads only out/theme_filter_stage2.csv (the themes with final = keep, with their people, archive_genres and story_words)
and in/titles.csv. For each kept theme, every title gets points:
  genre      the title's genre is the first genre of the theme +2, another genre of the theme +1   (archive_genres of the theme)
  actor      a person of the theme with the role actor is in the title's cast                       +6
  director   a person of the theme with the role director is the title's director                   +6
  words      the theme's story words found in the synopsis, in a genre of the theme only          +1 each, at most 3
A title is listed under a theme from MIN_SCORE points up (3 is the bar the pipeline uses). A title can fit several themes,
so each row also says whether the theme is the title's best one (`best_theme`, ties go to the higher-ranked theme).
Writes out/theme_movies_stage3.csv: one row for each theme and title.

    python tests/code-test/split_movies.py
"""

from __future__ import annotations

import csv
import re
from collections import defaultdict
from pathlib import Path

from .stages import stage_path

HERE = Path(__file__).resolve().parents[1]
DATA = HERE.parent / "data" / "out"
MIN_SCORE, GENRE_FIRST, GENRE_OTHER, ACTOR, DIRECTOR, WORD, MAX_WORDS = (
    3,
    2,
    1,
    6,
    6,
    1,
    3,
)
COLUMNS = [
    "theme_rank", "theme", "title_id", "kind", "series_id", "year", "genre", "director", "cast", "duration_min",
    "score", "genre_match", "actor_match", "director_match", "words_match", "best_theme",
]  # fmt: skip


def words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def split(text: str) -> list[str]:
    return [x.strip() for x in text.split(";") if x.strip()]


def people_with(theme: dict[str, str], role: str) -> list[str]:
    pairs = [p.rsplit(":", 1) for p in split(theme.get("people", "")) if ":" in p]
    return [name.strip() for name, r in pairs if r.strip() == role]


def name_in(name: str, text: str) -> bool:
    parts = {p for p in words(name) if len(p) > 1}
    return bool(parts) and parts <= words(text)


def match(theme: dict[str, str], title: dict[str, str]) -> dict[str, object] | None:
    """The points of a title for a theme and why, or None when it has none."""
    genres = split(theme.get("archive_genres", ""))
    in_genre = title["genre"] in genres
    actor = next(
        (a for a in people_with(theme, "actor") if name_in(a, title["cast"])), ""
    )
    director = next(
        (
            d
            for d in people_with(theme, "director")
            if d.lower() == title.get("director", "").strip().lower()
        ),
        "",
    )
    said = title.get("synopsis", "").lower()
    hits = [
        w for w in split(theme.get("story_words", "")) if in_genre and w.lower() in said
    ][:MAX_WORDS]
    if not (in_genre or actor or director):
        return None
    score = (
        (GENRE_FIRST if title["genre"] == genres[0] else GENRE_OTHER if in_genre else 0)
        + (ACTOR if actor else 0)
        + (DIRECTOR if director else 0)
        + WORD * len(hits)
    )
    return {
        "score": score,
        "genre_match": "yes" if in_genre else "no",
        "actor_match": actor,
        "director_match": director,
        "words_match": "; ".join(hits),
    }


def split_movies(
    themes: list[dict[str, str]], titles: list[dict[str, str]]
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for th in themes:
        for t in titles:
            m = match(th, t)
            if m and int(str(m["score"])) >= MIN_SCORE:
                rows.append({
                    "theme_rank": th["rank"], "theme": th["theme"], "title_id": t["title_id"], "kind": t["kind"], "series_id": t["series_id"],
                    "year": t["year"], "genre": t["genre"], "director": t.get("director", ""), "cast": t["cast"], "duration_min": t["duration_min"],
                } | m)  # fmt: skip
    best: dict[
        str, tuple[int, int]
    ] = {}  # title -> (score, -theme rank): the higher wins
    for r in rows:
        key = (int(str(r["score"])), -int(str(r["theme_rank"])))
        best[str(r["title_id"])] = max(best.get(str(r["title_id"]), key), key)
    for r in rows:
        r["best_theme"] = (
            "yes"
            if best[str(r["title_id"])]
            == (int(str(r["score"])), -int(str(r["theme_rank"])))
            else "no"
        )
    return sorted(
        rows,
        key=lambda r: (
            int(str(r["theme_rank"])),
            -int(str(r["score"])),
            str(r["title_id"]),
        ),
    )


def main(
    src: Path = DATA / "in", out: Path = DATA / "output"
) -> list[dict[str, object]]:
    with (stage_path(out, "theme_filter_stage2.csv")).open(
        encoding="utf-8", newline=""
    ) as f:
        kept = [r for r in csv.DictReader(f) if r["final"] == "keep"]
    with (src / "titles.csv").open(encoding="utf-8", newline="") as f:
        titles = list(csv.DictReader(f))
    rows = split_movies(kept, titles)
    with (stage_path(out, "theme_movies_stage3.csv")).open(
        "w", encoding="utf-8", newline=""
    ) as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return rows


def report(result: list[dict[str, object]]) -> None:
    by: dict[str, list[dict[str, object]]] = defaultdict(list)
    for r in result:
        by[str(r["theme"])].append(r)
    for t, rs in by.items():
        hours = sum(float(str(r["duration_min"])) for r in rs) / 60
        print(
            f"{t:16} {len(rs):4} titles  {hours:7.1f} h  best here {sum(r['best_theme'] == 'yes' for r in rs):4}  people {sum(bool(r['actor_match'] or r['director_match']) for r in rs):3}"
        )
    print(
        f"{len({r['title_id'] for r in result})} different titles, {len(result)} rows -> out/theme_movies_stage3.csv"
    )


if __name__ == "__main__":
    report(main())
