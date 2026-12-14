"""channel_episodes: the newest episode of a channel, with its year and hours, and nothing for a channel with only films."""

from data.channel_episodes import latest_episode  # noqa: E402


def _t(tid: str, kind: str, year: str, title: str) -> dict[str, str]:
    return {"title_id": tid, "kind": kind, "release_year": year, "title": title}


def test_the_newest_episode_wins_and_a_tie_goes_to_the_higher_id_and_films_are_ignored() -> (
    None
):
    titles = [
        _t("T1", "episode", "2005", "Show Ep 1"),
        _t("T9", "film", "2010", "Film"),
        _t("T2", "episode", "2008", "Show Ep 2"),
        _t("T3", "episode", "2008", "Other Ep 1"),
    ]
    assert latest_episode(titles, {"T3": 41.25}) == ("Other Ep 1", "2008", 41.2)
    assert latest_episode(titles, {}) == (
        "Other Ep 1",
        "2008",
        0.0,
    )  # no viewing row: 0 hours


def test_a_channel_with_only_films_has_no_latest_episode() -> None:
    assert latest_episode([_t("T9", "film", "2010", "Film")], {}) is None
