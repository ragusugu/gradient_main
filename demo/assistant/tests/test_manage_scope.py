import json

from demo.assistant.catalog import export_context
from demo.assistant.models import Context
from demo.assistant.tests.test_assistant import no_network as no_network
from demo.assistant.tests.test_gateway import CATALOG, ROOT, make_app


def test_manage_receipts_follow_the_selected_workflow_scope(tmp_path, monkeypatch):
    _, repo, _ = make_app(tmp_path, monkeypatch)
    for number in [1, 2]:
        repo.put("spec", f"s{number}", "alice", "draft", {})
        repo.put(
            "proposal",
            f"p{number}",
            "alice",
            "ready",
            {"spec_id": f"s{number}", "digest": f"d{number}"},
        )
        repo.put(
            "emission", f"e{number}", "alice", "published", {"digest": f"d{number}"}
        )
    result = export_context(
        ROOT,
        repo,
        {"email": "alice"},
        Context(business_area_id="media", screen="manage", spec_id="s1"),
        lambda: CATALOG,
        lambda job: {},
        lambda p: p["body"],
    )
    facts = json.loads(
        next(s.text for s in result.live_sources if s.kind == "live_manage")
    )
    assert facts["proposal_count"] == 1 and facts["emission_receipt_count"] == 1
    assert facts["receipts"][0]["id"] == "e1"
