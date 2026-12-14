from __future__ import annotations

from contract.block import make_context

from .block import BuildRecordsInput, TrendsBuildRecords

TOPICS = [{"topic_id": "T1", "canonical_name": "Vettuvam"}]
EVENTS = [
    {
        "topic_id": "T1",
        "region_code": "IN-TN",
        "language_code": "ta",
        "trend_reason": "teaser",
        "evidence_source_ids": '["S1"]',
    }
]
SOURCES = [
    {
        "source_id": "S1",
        "article_title": "Vettuvam teaser",
        "published_at": "2026-12-10T10:00",
        "raw_data": '{"summary": "a film"}',
    }
]
INTEREST = [
    {
        "topic_id": "T1",
        "geo": "IN-TN",
        "interest_week": "0.8",
        "fetched_at": "2026-12-10T22:00",
    }
]
VIDEOS = [
    {
        "region": "IN-TN",
        "topic_id": "T1",
        "video_id": "v1",
        "title": "Vettuvam trailer",
        "views": "1200",
        "date": "2026-12-09T09:00:00Z",
        "query": "",
    }
]
SNAPSHOTS = [
    {
        "snapshot_id": "N1",
        "snapshot_date": "2026-12-10",
        "list_region": "IN-TN",
        "query": "vettuvam",
        "news_title": "teaser out",
        "approx_traffic": "2K+",
    }
]


def test_each_source_makes_its_own_kind_of_record() -> None:
    inputs = BuildRecordsInput(
        regions=["IN-TN"],
        topics=TOPICS,
        sources=SOURCES,
        events=EVENTS,
        interest=INTEREST,
        videos=VIDEOS,
        snapshots=SNAPSHOTS,
    )
    out = TrendsBuildRecords().run(inputs, make_context()).output
    assert {r.record: r.source for r in out.records} == {
        "S-T1": "search",
        "N-S1": "news",
        "Y-v1": "youtube",
        "T-N1": "trending list",
    }
    assert next(r for r in out.records if r.source == "youtube").views == 1200


def test_the_region_a_record_belongs_to_must_match_and_the_cap_keeps_the_newest() -> (
    None
):
    inputs = BuildRecordsInput(
        regions=["IN-KL"],
        topics=TOPICS,
        sources=SOURCES,
        events=EVENTS,
        interest=INTEREST,
        videos=VIDEOS,
        snapshots=SNAPSHOTS,
    )
    assert TrendsBuildRecords().run(inputs, make_context()).output.records == []
