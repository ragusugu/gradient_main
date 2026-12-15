"""break_plan: breaks fall at exact film minutes, the on-air time follows, and nothing is tied to one rule."""

from blocks.fast_schedule_pool.break_plan import (
    ad_spots,
    break_for_target,
    break_marks,
    expected_sold,
    load_rules,
    on_air_minutes,
    rule_for,
    timeline,
)  # noqa: E402


def test_breaks_fall_every_segment_but_never_at_the_end_of_the_film() -> None:
    assert break_marks(120, 15) == [
        15,
        30,
        45,
        60,
        75,
        90,
        105,
    ]  # 120 is the end: no break there
    assert break_marks(125, 15) == [15, 30, 45, 60, 75, 90, 105, 120]
    assert break_marks(120, 20) == [20, 40, 60, 80, 100] and break_marks(10, 15) == []


def test_on_air_time_is_the_film_plus_its_breaks_for_any_rule() -> None:
    assert on_air_minutes(120, 15, 10) == 190 and on_air_minutes(120, 20, 12) == 180
    assert on_air_minutes(148, 15, 10) == 238 and on_air_minutes(10, 15, 10) == 10
    assert on_air_minutes(120, 15, 15) == 225  # a 15-minute break: 7 breaks of 15


def test_the_timeline_alternates_film_and_breaks_and_adds_up() -> None:
    parts = timeline(40, 15, 10)  # film 0-15, break, film 15-30, break, film 30-40
    assert [p["part"] for p in parts] == ["film", "break", "film", "break", "film"]
    assert [(p["from"], p["to"]) for p in parts] == [
        (0, 15),
        (15, 25),
        (25, 40),
        (40, 50),
        (50, 60),
    ]
    assert [(p["film_from"], p["film_to"]) for p in parts if p["part"] == "film"] == [
        (0, 15),
        (15, 30),
        (30, 40),
    ]
    assert parts[-1]["to"] == on_air_minutes(40, 15, 10)


def test_the_break_needed_for_a_target_and_the_ad_spots() -> None:
    assert (
        abs(break_for_target(120, 15, 240) - 120 / 7) < 1e-9
    )  # 7 breaks share the 120 extra minutes
    assert break_for_target(10, 15, 60) == 0.0
    assert ad_spots(10, 30) == 20 and ad_spots(12, 30) == 24 and ad_spots(10, 15) == 40
    assert expected_sold(20, 0.45) == 9.0


def test_rules_come_from_the_json_with_a_default_and_a_rule_for_a_daypart() -> None:
    rules = load_rules()
    assert (
        rule_for(rules)["name"] == rules["default"]
        and rule_for(rules, "morning")["break_minutes"] > 0
    )
    rules = {
        "default": "a",
        "rules": {
            "a": {"segment_minutes": 15, "break_minutes": 10},
            "b": {"segment_minutes": 30, "break_minutes": 5},
        },
        "by_daypart": {"prime time": "b"},
    }
    assert (
        rule_for(rules, "prime time")["segment_minutes"] == 30
        and rule_for(rules, "morning")["segment_minutes"] == 15
    )
