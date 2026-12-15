from __future__ import annotations

from contract.block import make_context

from .block import FindFilmsInput, PredictFindFilms


def test_an_actor_event_lists_the_films_of_the_actor_the_channel_holds() -> None:
    event = {
        "event_id": "E1",
        "date": "2026-12-28",
        "name": "Gayathri Selvam birthday",
        "kind": "ceremony",
        "language": "ta",
        "state": "IN-TN",
        "suggested_note": "film tribute",
    }
    other = {**event, "event_id": "E2", "name": "Pongal", "kind": "festival"}
    out = (
        PredictFindFilms()
        .run(
            FindFilmsInput(
                workspace="data/out",
                source="data/out",
                events=[{"channel_id": "FC02", "events": [event, other]}],
            ),
            make_context(),
        )
        .output
    )
    (item,) = out.films[0].events  # Pongal names no actor, so only E1 is looked at
    assert item.event_id == "E1" and item.what == "birthday"
    assert item.films and all(f.theme for f in item.films)
