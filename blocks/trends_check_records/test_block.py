from __future__ import annotations

from contract.block import make_context
from scout.themes import Record

from .block import CheckRecordsInput, TrendsCheckRecords


def rec(i: str, topic: str, themes: list[str]) -> Record:
    return Record(
        record=i,
        region="IN-TN",
        source="news",
        title="t",
        text="t",
        topic_id=topic,
        themes=themes,
    )


def test_without_an_agent_a_bare_record_takes_the_themes_of_its_trend() -> None:
    records = [
        rec("N-1", "T1", ["police"]),
        rec("N-2", "T1", ["police"]),
        rec("N-3", "T1", []),
    ]
    out = (
        TrendsCheckRecords()
        .run(
            CheckRecordsInput(regions=["IN-TN"], records=records),
            make_context(settings={"use_agent": False}),
        )
        .output
    )
    bare = out.records[2]
    assert (
        bare.themes == ["police"]
        and bare.check == "inherited"
        and "1 took the themes" in out.summary
    )
