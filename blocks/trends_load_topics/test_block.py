from __future__ import annotations

import pytest

from contract.block import make_context
from usecase.run import ROOT

from .block import LoadTopicsInput, TrendsLoadTopics

pytestmark = pytest.mark.skipif(
    not (ROOT / "data/out/live").is_dir(),
    reason="needs the saved collection in data/out/live",
)


def test_the_topics_of_the_saved_collection_are_loaded_for_the_chosen_regions() -> None:
    out = TrendsLoadTopics().run(LoadTopicsInput(), make_context()).output
    assert out.regions == ["IN-TN"] and out.topics and "topic_id" in out.topics[0]


def test_a_folder_outside_data_or_an_unknown_region_is_refused() -> None:
    with pytest.raises(ValueError):
        TrendsLoadTopics().run(
            LoadTopicsInput(), make_context(settings={"source_dir": "fast"})
        )
    with pytest.raises(ValueError):
        TrendsLoadTopics().run(
            LoadTopicsInput(), make_context(settings={"regions": ["XX"]})
        )
