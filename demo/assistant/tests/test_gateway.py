import json
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from demo.assistant.api import create_app
from demo.assistant.catalog import export_context, resource_record
from demo.assistant.gateway import install_routes
from demo.assistant.models import Context, Filter, digest
from demo.assistant.security import sign
from demo.assistant.settings import Settings
from demo.assistant.tests.test_assistant import Chat, engine
from demo.assistant.tests.test_assistant import no_network as no_network
from demo.media_api.repository import Repository

ROOT = Path(__file__).resolve().parents[3]
CATALOG = {
    "workflow": {"steps": [{"id": "future-step", "block": "future_block"}]},
    "blocks": [
        {
            "step_id": "future-step",
            "manifest": {
                "name": "future_block",
                "version": "2.0",
                "new_optional_field": "new meaning",
            },
        }
    ],
}


def make_app(tmp_path, monkeypatch, *, actor=None):
    repo = Repository(tmp_path)
    config = Settings({"ASSISTANT_SIGNING_KEY": "x" * 40})
    monkeypatch.setattr(Settings, "load", lambda root=None: config)
    app = FastAPI()
    install_routes(
        app,
        root=ROOT,
        repo=repo,
        session=lambda: actor if actor is not None else {"email": "alice", "role": "author"},
        catalog=lambda actor: CATALOG,
        results_reader=lambda job: {},
    )
    return app, repo, config


@pytest.mark.parametrize("status", [401, 403, 404, 409, 413, 422, 429, 500, 502, 503, 504])
def test_streaming_gateway_preserves_upstream_error_status(tmp_path, monkeypatch, status):
    app, _, _ = make_app(tmp_path, monkeypatch)
    async_client = httpx.AsyncClient
    transport = httpx.MockTransport(
        lambda request: httpx.Response(status, json={"detail": "private server details"})
    )
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kwargs: async_client(transport=transport, **kwargs)
    )
    with TestClient(app) as client:
        response = client.post(
            "/api/media/assistant/messages",
            json={"question": "Explain business areas", "stream": True},
        )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "event: final" not in response.text
    assert "private server details" not in response.text
    payload = json.loads(response.text.split("data: ", 1)[1])
    assert payload["status"] == status
    assert payload["code"] == (
        "service_unavailable" if status >= 500 else "request_failed"
    )


@pytest.mark.parametrize("failure", [httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout])
def test_streaming_gateway_connection_failures_enable_local_guide(
    tmp_path, monkeypatch, failure
):
    app, _, _ = make_app(tmp_path, monkeypatch)
    async_client = httpx.AsyncClient

    def fail(request):
        raise failure("private connection details", request=request)

    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: async_client(transport=httpx.MockTransport(fail), **kwargs),
    )
    with TestClient(app) as client:
        response = client.post(
            "/api/media/assistant/messages",
            json={"question": "Explain business areas", "stream": True},
        )
    payload = json.loads(response.text.split("data: ", 1)[1])
    assert payload["code"] == "service_unavailable"
    assert payload["status"] == 503
    assert "private connection details" not in response.text


def test_streaming_gateway_reports_disconnect_after_progress(tmp_path, monkeypatch):
    app, _, _ = make_app(tmp_path, monkeypatch)
    async_client = httpx.AsyncClient

    class DisconnectedStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'event: progress\ndata: {"message":"Reading sources"}\n\n'
            raise httpx.ReadError("private connection details")

    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: async_client(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(200, stream=DisconnectedStream())
            ),
            **kwargs,
        ),
    )
    with TestClient(app) as client:
        response = client.post(
            "/api/media/assistant/messages",
            json={"question": "Explain business areas", "stream": True},
        )
    assert "event: progress" in response.text
    assert "event: final" not in response.text
    payload = json.loads(response.text.split("event: error\ndata: ", 1)[1])
    assert payload["code"] == "service_unavailable"
    assert payload["status"] == 503
    assert "private connection details" not in response.text


@pytest.mark.parametrize(
    ("failure", "expected_code", "expected_status"),
    [
        (PermissionError, "request_failed", 404),
        (ValueError, "request_failed", 422),
        (RuntimeError, "generation_failed", None),
    ],
)
def test_streaming_answer_failures_keep_their_error_category(
    tmp_path, monkeypatch, failure, expected_code, expected_status
):
    app, _, config = make_app(tmp_path, monkeypatch)
    service = engine()

    def fail(*args):
        raise failure("private generation details")

    monkeypatch.setattr(service, "answer", fail)
    assistant = create_app(service, config)
    async_client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: async_client(
            transport=httpx.ASGITransport(app=assistant), **kwargs
        ),
    )
    with TestClient(app) as client:
        response = client.post(
            "/api/media/assistant/messages",
            json={"question": "Explain business areas", "stream": True},
        )
    assert "event: final" not in response.text
    payload = json.loads(response.text.split("event: error\ndata: ", 1)[1])
    assert payload["code"] == expected_code
    assert payload.get("status") == expected_status
    assert "private generation details" not in response.text


@pytest.mark.parametrize("stream", [False, True], ids=["json", "stream"])
@pytest.mark.parametrize(
    ("dates", "expected_status"),
    [
        ({"observed_after": "2000-01-01T00:00:00Z"}, "answered"),
        ({"observed_before": "2100-01-01T00:00:00Z"}, "answered"),
        (
            {
                "observed_after": "2000-01-01T00:00:00Z",
                "observed_before": "2100-01-01T00:00:00Z",
            },
            "answered",
        ),
        (
            {
                "observed_after": "2000-01-01T05:30:00+05:30",
                "observed_before": "2099-12-31T19:00:00-05:00",
            },
            "answered",
        ),
        ({"observed_after": "2100-01-01T00:00:00Z"}, "insufficient_evidence"),
        ({"observed_before": "2000-01-01T00:00:00Z"}, "insufficient_evidence"),
    ],
    ids=["after", "before", "both", "timezone-offsets", "future-only", "past-only"],
)
def test_date_filters_round_trip_through_gateway(
    tmp_path, monkeypatch, stream, dates, expected_status
):
    app, _, config = make_app(tmp_path, monkeypatch)
    chat = Chat()
    service = engine(chat)
    received = []
    original_answer = service.answer

    def answer(question, knowledge, filters, *args):
        received.append(filters)
        return original_answer(question, knowledge, filters, *args)

    monkeypatch.setattr(service, "answer", answer)
    assistant = create_app(service, config)
    async_client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: async_client(
            transport=httpx.ASGITransport(app=assistant), **kwargs
        ),
    )
    filters = {"kinds": ["capabilities"], **dates}
    with TestClient(app) as client:
        response = client.post(
            "/api/media/assistant/messages",
            json={
                "question": "Explain business areas",
                "context": {"business_area_id": "product"},
                "filters": filters,
                "stream": stream,
            },
        )

    assert response.status_code == 200, response.text
    assert received == [Filter.model_validate(filters)]
    if stream:
        final = next(
            frame
            for frame in response.text.split("\n\n")
            if frame.startswith("event: final\n")
        )
        result = json.loads(final.split("data: ", 1)[1])
    else:
        result = response.json()
    assert result["status"] == expected_status
    if expected_status == "answered":
        assert result["citations"]
    else:
        assert not result["citations"]
        assert not chat.prompts


@pytest.mark.parametrize("stream", [False, True], ids=["json", "stream"])
@pytest.mark.parametrize("field", ["observed_after", "observed_before"])
@pytest.mark.parametrize("date", ["2026-12-14T12:00:00", "invalid-date"])
def test_invalid_date_filters_rejected_before_forwarding(
    tmp_path, monkeypatch, stream, field, date
):
    app, _, _ = make_app(tmp_path, monkeypatch)

    def unexpected_client(**kwargs):
        pytest.fail("Invalid date filter reached the Assistant service")

    monkeypatch.setattr(httpx, "AsyncClient", unexpected_client)
    with TestClient(app) as client:
        response = client.post(
            "/api/media/assistant/messages",
            json={
                "question": "Explain business areas",
                "context": {"business_area_id": "product"},
                "filters": {field: date},
                "stream": stream,
            },
        )
    assert response.status_code == 422


def test_json_context_versioned_citation_and_saved_history(tmp_path, monkeypatch):
    actor = {"email": "alice", "role": "author"}
    app, repo, config = make_app(tmp_path, monkeypatch, actor=actor)
    repo.put("dataset", "data", "alice", "registered", {"format": "CSV"})
    repo.put("spec", "draft", "alice", "draft", {"setup": {"goal": "Original goal"}})
    repo.put("job", "run", "alice", "running", {"spec_id": "draft", "dataset_id": "data"})
    chat = Chat(
        [{
            "status": "answered",
            "text": "The selected run is currently running.",
            "source_ids": ["S1"],
        }]
    )
    assistant = create_app(engine(chat), config)
    async_client = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: async_client(transport=httpx.ASGITransport(app=assistant), **kwargs),
    )

    prefix = "/api/media/assistant"
    context = {
        "business_area_id": "media",
        "screen": "runs",
        "spec_id": "draft",
        "dataset_id": "data",
        "run_id": "run",
    }
    question = "What is the current status of my run?"
    with TestClient(app) as client:
        response = client.post(f"{prefix}/messages", json={"question": question, "context": context})
        assert response.status_code == 200, response.text
        answer = response.json()
        assert answer["status"] == "answered"
        model_input = json.loads(chat.prompts[0][1][-1].content)
        evidence = {entry["kind"]: json.loads(entry["text"]) for entry in model_input["evidence"] if entry["live"]}
        assert evidence["live_run"]["state"] == "running"
        assert evidence["live_spec"]["setup"]["goal"] == "Original goal"
        assert evidence["live_dataset"]["registered_record"]["body"]["format"] == "CSV"
        citation = answer["citations"][0]
        assert client.get(citation["uri"]).json()["version"] == citation["version"]
        repo.put("job", "run", "alice", "failed", {"spec_id": "draft", "dataset_id": "data"})
        assert client.get(citation["uri"]).status_code == 409

        history_url = f"{prefix}/history"
        selection = {"business_area_id": "media"}
        detail = {**selection, "conversation_id": answer["conversation_id"]}
        listing = client.get(history_url, params=selection).json()
        assert listing["conversations"][0]["id"] == answer["conversation_id"]
        saved = client.get(history_url, params=detail).json()["messages"][0]
        assert saved["question"] == question and saved["citations"] == answer["citations"]
        assert client.get(history_url, params={**detail, "business_area_id": "product"}).status_code == 404
        actor["email"] = "bob"
        assert client.get(history_url, params=selection).json()["conversations"] == []
        assert client.get(history_url, params=detail).status_code == 404


def test_resource_ownership_and_business_area_checks(tmp_path, monkeypatch):
    app, repo, _ = make_app(tmp_path, monkeypatch)
    repo.put(
        "dataset", "bob-data", "bob", "registered", {"title": "Bob private dataset"}
    )
    with TestClient(app) as client:
        response = client.post(
            "/api/media/assistant/context", json={"business_area_id": "media"}
        )
        assert response.status_code == 200 and "Bob private" not in response.text
        assert (
            client.post(
                "/api/media/assistant/context",
                json={"business_area_id": "media", "dataset_id": "bob-data"},
            ).status_code
            == 404
        )
        assert (
            client.post(
                "/api/media/assistant/context",
                json={"business_area_id": "media", "subject_ids": ["foreign-subject"]},
            ).status_code
            == 404
        )


def test_new_compatible_block_export_does_not_need_assistant_code_changes(
    tmp_path, monkeypatch
):
    _, repo, _ = make_app(tmp_path, monkeypatch)
    result = export_context(
        ROOT,
        repo,
        {"email": "alice"},
        Context(business_area_id="media", step_id="future-step"),
        lambda: CATALOG,
        lambda job: {},
    )
    assert any("new_optional_field" in s.text for s in result.sources)
    assert len([s for s in result.sources if s.kind == "block_contract"]) == 1


def test_raw_snapshots_require_signed_body_owner_type_and_current_hash(
    tmp_path, monkeypatch
):
    app, repo, config = make_app(tmp_path, monkeypatch)
    item = repo.put(
        "dataset",
        "alice-data",
        "alice",
        "registered",
        {"rows": [1, 2], "apiKey": "never archive"},
    )
    path = "/api/media/assistant/internal/resource"
    value = {
        "owner_email": "alice",
        "kind": "dataset",
        "resource_id": "alice-data",
        "content_hash": digest(resource_record(item)),
    }
    with TestClient(app) as client:

        def send(payload):
            raw = json.dumps(payload).encode()
            return client.post(
                path,
                content=raw,
                headers={
                    "X-Assistant-Delegation": sign(config.secret, raw, audience=path)
                },
            )

        assert client.post(path, json=value).status_code == 401
        response = send(value)
        assert response.status_code == 200 and response.json()["record"]["body"] == {
            "rows": [1, 2]
        }
        assert send({**value, "owner_email": "bob"}).status_code == 404
        assert send({**value, "kind": "session"}).status_code == 404
        assert send({**value, "content_hash": "outdated"}).status_code == 409


def test_manage_reader_uses_backend_validator_and_preserves_approval_history(
    tmp_path, monkeypatch
):
    _, repo, _ = make_app(tmp_path, monkeypatch)
    repo.put("proposal", "ready-one", "alice", "ready", {"spec_id": "s", "revision": 1})
    repo.put(
        "proposal", "approved-old", "alice", "approved", {"spec_id": "s", "revision": 1}
    )

    def validate(item):
        if item["id"] == "approved-old":
            raise HTTPException(409, "Proposal expired")
        return item["body"]

    result = export_context(
        ROOT,
        repo,
        {"email": "alice"},
        Context(business_area_id="media", screen="manage"),
        lambda: CATALOG,
        lambda job: {},
        validate,
    )
    facts = json.loads(
        next(s.text for s in result.live_sources if s.kind == "live_manage")
    )
    assert (
        facts["snapshot_ready_count"] == 1
        and facts["stored_state_counts"]["approved"] == 1
    )
    old = next(p for p in facts["proposals"] if p["id"] == "approved-old")
    assert (
        old["snapshot_current"] is False
        and old["validation_reason"] == "Proposal expired"
    )


def test_manage_reader_does_not_treat_unverified_snapshots_as_ready(
    tmp_path, monkeypatch
):
    _, repo, _ = make_app(tmp_path, monkeypatch)
    repo.put("proposal", "one", "alice", "ready", {})
    result = export_context(
        ROOT,
        repo,
        {"email": "alice"},
        Context(business_area_id="media", screen="manage"),
        lambda: CATALOG,
        lambda job: {},
    )
    facts = json.loads(
        next(s.text for s in result.live_sources if s.kind == "live_manage")
    )
    assert (
        facts["snapshot_ready_count"] == 0
        and facts["validation_unavailable_count"] == 1
    )
