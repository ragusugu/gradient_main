import json

import httpx
from fastapi.testclient import TestClient

from demo.assistant.tests.test_assistant import no_network as no_network
from demo.assistant.tests.test_gateway import make_app


def test_ui_preview_is_sanitized_scoped_and_unverified(tmp_path, monkeypatch):
    app, _, _ = make_app(tmp_path, monkeypatch)
    captured = []

    async def post(self, url, **kwargs):
        captured.append(json.loads(kwargs["content"]))
        return httpx.Response(200, json={"ok": True})

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    with TestClient(app) as client:
        response = client.post(
            "/api/media/assistant/messages",
            json={
                "question": "Explain this draft",
                "context": {"business_area_id": "media"},
                "preview": {
                    "title": "Draft",
                    "nodes": [],
                    "edges": [],
                    "values": {"goal": "Draft goal", "apiKey": "must not travel"},
                },
            },
        )
    assert response.status_code == 200
    evidence = next(
        s for s in captured[0]["knowledge"]["sources"] if s["kind"] == "client_draft"
    )
    assert (
        evidence["scope"]["business_area_id"] == "media"
        and evidence["live"] is False
        and evidence["uri"] == ""
    )
    assert "must not travel" not in json.dumps(captured)
    assert "unverified" in evidence["metadata"]["authority"]
    assert captured[0]["request"]["preview"] is None


def test_oversized_draft_is_rejected_before_forwarding(tmp_path, monkeypatch):
    app, _, _ = make_app(tmp_path, monkeypatch)
    with TestClient(app) as client:
        response = client.post(
            "/api/media/assistant/messages",
            json={
                "question": "Explain draft",
                "context": {"business_area_id": "media"},
                "preview": {"values": {"goal": "x" * 64001}},
            },
        )
    assert response.status_code == 413
