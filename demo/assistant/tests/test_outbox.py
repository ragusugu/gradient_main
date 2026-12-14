from demo.assistant.catalog import retrieval_record
from demo.assistant.outbox import acknowledge, pending
from demo.media_api.repository import Repository


def test_changes_are_durable_coalesced_and_do_not_lose_new_revisions(tmp_path):
    repo = Repository(tmp_path)
    repo.put("spec", "one", "alice", "draft", {"title": "First"})
    first = pending(repo)["changes"]
    assert len(first) == 1
    repo.put("spec", "one", "alice", "draft", {"title": "Changed"})
    acknowledge(repo, first, True)
    current = pending(Repository(tmp_path))["changes"]
    assert len(current) == 1 and current[0]["content_hash"] != first[0]["content_hash"]
    acknowledge(repo, current, True)
    assert pending(repo)["changes"] == []


def test_session_and_heartbeat_writes_do_not_enqueue_embedding_jobs(tmp_path):
    repo = Repository(tmp_path)
    repo.put("session", "session-id", "alice", "active", {"token": "not-for-indexing"})
    assert pending(repo)["changes"] == []
    repo.put(
        "job",
        "run-id",
        "alice",
        "running",
        {"heartbeat": 1, "pid": 1, "status": "running"},
    )
    acknowledge(repo, pending(repo)["changes"], True)
    repo.put(
        "job",
        "run-id",
        "alice",
        "running",
        {"heartbeat": 2, "pid": 2, "status": "running"},
    )
    assert pending(repo)["changes"] == []
    repo.put(
        "job", "run-id", "alice", "complete", {"heartbeat": 2, "status": "complete"}
    )
    assert len(pending(repo)["changes"]) == 1


def test_failed_index_is_retained_with_backoff(tmp_path):
    repo = Repository(tmp_path)
    repo.put("dataset", "data-id", "alice", "ready", {"tables": []})
    queued = pending(repo)["changes"]
    acknowledge(repo, queued, False)
    assert pending(repo)["changes"] == []
    with repo.db() as db:
        assert db.execute("SELECT attempts FROM assistant_outbox").fetchone()[0] == 1


def test_large_resources_are_projected_with_exact_coverage_and_full_hash():
    value = {
        "id": "dataset",
        "revision": 1,
        "state": "registered",
        "body": {"rows": [{"value": "x" * 1000} for _ in range(100)]},
    }
    projected = retrieval_record(value)
    rows = projected["knowledge_projection"]["body"]["rows"]
    assert rows["total_items"] == 100 and rows["truncated"] and len(rows["items"]) == 20
    changed = {**value, "body": {"rows": [*value["body"]["rows"], {"value": "new"}]}}
    assert (
        retrieval_record(changed)["full_snapshot_hash"]
        != projected["full_snapshot_hash"]
    )
