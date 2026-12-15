from __future__ import annotations

from contract.block import make_context

from .block import PredictReadThemes, ReadThemesInput


def test_it_lists_the_themes_a_channel_holds_with_hours_and_whether_it_plans_them() -> (
    None
):
    out = (
        PredictReadThemes()
        .run(
            ReadThemesInput(
                workspace="data/out",
                source="data/out",
                channels=["FC01", "FC03"],
            ),
            make_context(),
        )
        .output
    )
    fc01 = out.themes[0]
    assert fc01.channel_id == "FC01" and fc01.themes
    assert any(t.planned for t in fc01.themes) and all(t.hours > 0 for t in fc01.themes)
    assert any(t.planned for t in out.themes[1].themes)  # FC03 plans its comedy themes
