"""split_movies: titles are listed under a theme from 3 points up, and each says which theme is its best one."""

from blocks.fast_split_movies.split_movies import split_movies  # noqa: E402


def _theme(
    rank: str, name: str, genres: str, words: str = "", people: str = ""
) -> dict[str, str]:
    return {
        "rank": rank,
        "theme": name,
        "archive_genres": genres,
        "story_words": words,
        "people": people,
    }


def _t(
    tid: str, genre: str, cast: str, synopsis: str, director: str = ""
) -> dict[str, str]:
    return {
        "title_id": tid,
        "kind": "film",
        "series_id": "",
        "year": "2000",
        "genre": genre,
        "director": director,
        "cast": cast,
        "duration_min": "100",
        "synopsis": synopsis,
    }


def test_titles_split_among_themes_by_genre_people_and_words() -> None:
    police = _theme(
        "1",
        "police",
        "crime; action",
        "inspector; custody",
        "Arya:actor; Pa. Ranjith:director",
    )
    family = _theme("2", "family", "family; drama", "festival")
    titles = [
        _t("T1", "crime", "A B", "An inspector in custody."),  # 2 + 2 words = 4
        _t(
            "T2", "drama", "Arya", "A quiet story."
        ),  # genre +1 (not first, family) ... actor +6 for police, but drama is not a police genre
        _t("T3", "crime", "C D", "Nothing here.", "Pa. Ranjith"),  # 2 + director 6 = 8
        _t("T4", "family", "E F", "A festival at home."),  # family 2 + word 1 = 3
        _t("T5", "action", "G H", "No words."),  # only 2 points: not listed
    ]
    rows = split_movies([police, family], titles)
    by = {(r["theme"], r["title_id"]): r for r in rows}
    assert set(by) == {
        ("police", "T1"),
        ("police", "T2"),
        ("police", "T3"),
        ("family", "T4"),
    }  # T5 has 2 points, family needs a genre match
    assert (
        by[("police", "T3")]["director_match"] == "Pa. Ranjith"
        and by[("police", "T3")]["score"] == 8
    )
    assert (
        by[("police", "T2")]["actor_match"] == "Arya"
        and by[("police", "T2")]["score"] == 6
    )  # a person is enough without the genre
    assert (
        by[("police", "T1")]["words_match"] == "inspector; custody"
        and by[("police", "T1")]["score"] == 4
    )
    assert [r["title_id"] for r in rows if r["theme"] == "police"] == [
        "T3",
        "T2",
        "T1",
    ]  # best score first
    assert all(r["best_theme"] == "yes" for r in rows)


def test_a_title_in_two_themes_is_best_in_the_higher_scoring_one_and_ties_go_to_the_higher_rank() -> (
    None
):
    a = _theme("1", "a", "drama", "x; y; z")
    b = _theme("2", "b", "drama", "x; y; z")
    c = _theme("3", "c", "drama; crime", "x; y")
    t = _t("T1", "drama", "A B", "x y z")
    rows = split_movies([a, b, c], [t])
    assert {r["theme"]: r["best_theme"] for r in rows} == {
        "a": "yes",
        "b": "no",
        "c": "no",
    }  # a and b tie at 5: the first rank wins
