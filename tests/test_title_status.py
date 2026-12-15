from datetime import date, timedelta

from blocks.fast_title_status import title_status as ts  # noqa: E402

S = {"poor_share": 0.4, "poor_min_airings": 3, "pause_weeks": 3, "strikes_to_retire": 2}
D0 = date(2026, 10, 1)


def airings(scores: list[float], gap: int = 4) -> list[tuple[date, float]]:
    return [(D0 + timedelta(days=gap * i), s) for i, s in enumerate(scores)]


def test_a_good_title_stays_active() -> None:
    st = ts.ladder(airings([1.0, 0.9, 1.2, 0.8, 1.1, 1.0]), S, date(2026, 12, 6))
    assert st["status"] == "active" and st["strikes"] == 0


def test_a_poor_title_is_paused_then_retried_then_retired() -> None:
    # 3 poor airings -> paused 3 weeks (to day 8+21); airings in the pause are ignored; 3 poor ones after it -> retired
    a = airings([0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1], gap=4)
    assert ts.ladder(a[:3], S, a[2][0])["status"] == "paused"
    assert ts.ladder(a, S, date(2026, 12, 6))["status"] == "retired"


def test_a_title_that_recovers_goes_back_to_active_and_loses_its_strike() -> None:
    a = airings([0.1] * 3 + [1.0] * 12)
    st = ts.ladder(a, S, date(2026, 12, 6))
    assert st["status"] == "active" and st["strikes"] == 0


def test_after_the_pause_the_title_is_on_retry_and_the_week_check_uses_the_first_day() -> (
    None
):
    a = airings([0.1] * 3)
    paused = ts.ladder(a, S, a[2][0] + timedelta(days=1))
    assert paused["status"] == "paused"
    assert (
        ts.ladder(a, S, date.fromisoformat(paused["paused_until"]))["status"] == "retry"
    )
    row = {"key": "T1", "status": "paused", "paused_until": paused["paused_until"]}
    until = date.fromisoformat(paused["paused_until"])
    assert ts.excluded([row], until - timedelta(days=1)) == {"T1"}
    assert ts.excluded([row], until) == set()


def test_the_regression_expects_more_in_prime_time_and_fewer_at_night() -> None:
    slots = [
        {"name": "night", "from": 0, "to": 12},
        {"name": "prime", "from": 12, "to": 24},
    ]
    hist = [
        {
            "kind": "film",
            "date": "2026-10-05",
            "start": "02:00",
            "viewing_hours": "100",
        },
        {
            "kind": "film",
            "date": "2026-10-06",
            "start": "03:00",
            "viewing_hours": "110",
        },
        {
            "kind": "film",
            "date": "2026-10-05",
            "start": "20:00",
            "viewing_hours": "1000",
        },
        {
            "kind": "film",
            "date": "2026-10-06",
            "start": "21:00",
            "viewing_hours": "900",
        },
    ]
    exp = ts.fit_expected(hist, slots, "ml")
    assert exp(hist[2]) > 5 * exp(hist[0])


def test_a_new_model_can_be_added_by_name_and_an_unknown_name_is_refused() -> None:
    import pytest

    ts.EXPECTED_MODELS["flat"] = lambda history, slots: lambda h: 500.0
    try:
        assert ts.fit_expected([], [], "flat")({}) == 500.0
    finally:
        del ts.EXPECTED_MODELS["flat"]
    with pytest.raises(KeyError):
        ts.fit_expected([], [], "nope")
