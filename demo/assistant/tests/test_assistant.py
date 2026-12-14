"""Key-free behavior tests. External network connections are forbidden here."""

import json
import socket
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from contract.model import Budget, Model, ModelError, RawReply
from demo.assistant.api import create_app
from demo.assistant.catalog import sanitized
from demo.assistant.embeddings import (
    EmbeddingBatch,
    EmbeddingModel,
    EmbeddingProfile,
    FoundryEmbeddingModel,
)
from demo.assistant.models import Context, Export, Filter, Question, Scope, Source
from demo.assistant.security import DelegationError, sign, verify
from demo.assistant.service import AssistantService
from demo.assistant.settings import Settings
from demo.assistant.storage import (
    Hit,
    MemoryArchive,
    MemoryStore,
    PostgresStore,
    public_scope,
)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    original_pair = socket.socketpair
    original_connect = socket.socket.connect
    original_connect_ex = socket.socket.connect_ex

    def denied(*args, **kwargs):
        raise AssertionError(
            "External network is forbidden in isolated assistant tests"
        )

    monkeypatch.setattr(socket.socket, "connect", denied)
    monkeypatch.setattr(socket.socket, "connect_ex", denied)
    monkeypatch.setattr(socket, "create_connection", denied)

    # Windows asyncio implements its private wakeup pipe using socketpair(),
    # which internally calls connect. Permit that OS-created pair only.
    def internal_pair(*args, **kwargs):
        with monkeypatch.context() as context:
            context.setattr(socket.socket, "connect", original_connect)
            context.setattr(socket.socket, "connect_ex", original_connect_ex)
            return original_pair(*args, **kwargs)

    monkeypatch.setattr(socket, "socketpair", internal_pair)


def test_network_guard_blocks_provider_connections():
    with (
        socket.socket() as client,
        pytest.raises(AssertionError, match="External network"),
    ):
        client.connect(("203.0.113.1", 443))


class Embeddings(EmbeddingModel):
    def __init__(self, version="1"):
        super().__init__(EmbeddingProfile("test", "deterministic", version, 3))

    def _embed(self, texts):
        return EmbeddingBatch(
            [[1.0, 0.2, 0.3] for _ in texts], len(texts), None, self.profile.fingerprint
        )


class Chat(Model):
    def __init__(self, replies=None):
        super().__init__("fake-gpt")
        self.prompts = []
        self.replies = replies or [
            {
                "status": "answered",
                "text": "The product organizes knowledge by business area. Its subject areas describe related business concepts.",
                "source_ids": ["S1"],
                "follow_ups": ["How do subject areas relate to business areas?"],
            }
        ]

    def _send(self, system, messages, max_tokens):
        self.prompts.append((system, messages))
        return RawReply(
            json.dumps(self.replies[min(len(self.prompts) - 1, len(self.replies) - 1)]),
            100,
            40,
        )


def scope(area="media", principal="alice", tenant="tenant-a"):
    return Scope(
        tenant_id=tenant,
        workspace_id="workspace-a",
        business_area_id=area,
        principal_id=principal,
    )


def source(
    text="Business areas organize subject areas and their related business concepts.",
    **kwargs,
):
    values = dict(
        source_id="guide",
        title="Business area guide",
        text=text,
        version="v1",
        kind="guide",
        scope=scope(),
        observed_at=datetime.now(UTC),
    )
    values.update(kwargs)
    return Source(**values)


def knowledge(sources=None, live=None):
    return Export(
        scope=scope(),
        context=Context(business_area_id="media"),
        sources=sources or [source()],
        live_sources=live or [],
    )


def engine(chat=None):
    return AssistantService(
        MemoryStore(), MemoryArchive(), Embeddings(), lambda: chat or Chat()
    )


def test_selected_contract_survives_competing_sources_and_exposes_declared_outputs():
    manifest = {
        "name": "parse_contracts",
        "inputs": [],
        "outputs": [{"name": "clauses", "type": "list[ParsedClause]"}],
        "data_needed": ["documents contracts/*.md"],
        "needs_approval": False,
    }
    selected = source(
        json.dumps({"step_id": "contracts", "manifest": manifest}),
        source_id="contracts",
        kind="block_contract",
        resource_ids=["contracts", "parse_contracts"],
    )
    others = [
        source(
            "Selected step workflow inputs outputs contract details " * 200,
            source_id=f"other-{i}",
        )
        for i in range(12)
    ]
    chat = Chat(
        [
            {
                "status": "answered",
                "text": "The parse_contracts block reads contract documents and produces clauses.",
                "source_ids": ["S1"],
                "points": [],
                "follow_ups": [],
            }
        ]
    )
    export = knowledge([*others, selected])
    export.context.step_id = "contracts"
    result = engine(chat).answer(
        Question(
            question="What does this selected step read and produce?",
            context=export.context,
        ),
        export,
    )
    assert result.status == "answered"
    assert result.citations[0].source_id == selected.storage_id
    excerpt = json.loads(result.citations[0].excerpt)
    assert excerpt["manifest"]["inputs"] == []
    assert excerpt["manifest"]["outputs"][0]["name"] == "clauses"
    assert excerpt["manifest"]["data_needed"] == ["documents contracts/*.md"]


def test_invented_block_identifier_is_repaired_even_with_a_valid_citation():
    export = knowledge(
        [source("The parse_contracts block reads contract text and produces clauses.")]
    )
    chat = Chat(
        [
            {
                "status": "answered",
                "text": "The save-contracts block reads contract text.",
                "source_ids": ["S1"],
            },
            {
                "status": "answered",
                "text": "The parse_contracts block reads contract text and produces clauses.",
                "source_ids": ["S1"],
            },
        ]
    )
    result = engine(chat).answer(
        Question(question="Explain the contract block", context=export.context), export
    )
    assert result.status == "answered" and "save-contracts" not in result.text
    assert len(chat.calls) == 2


def test_gpt_selection_does_not_inherit_pipeline_provider(monkeypatch):
    seen = {}

    def factory(values):
        seen.update(values)
        return "configured-gpt"

    monkeypatch.setattr("demo.assistant.settings.make_model", factory)
    result = Settings(
        {"MODEL_PROVIDER": "foundry", "MODEL_ID": "DeepSeek-V4.1-Flash-1017"}
    ).chat_model()
    assert result == "configured-gpt"
    assert seen["MODEL_PROVIDER"] == "azure"
    assert seen["MODEL_ID"] == "gradient-gpt-6-1-sol"
    assert seen["MODEL_BUDGET_USD"] == "0.25"


@pytest.mark.parametrize(
    "name", ["DeepSeek-V4.1-Flash-1017", "local", "deepseek-gpt-proxy", ""]
)
def test_non_gpt_configuration_rejected(name):
    with pytest.raises(ValueError, match="Foundry GPT"):
        Settings({"ASSISTANT_CHAT_DEPLOYMENT": name}).chat_model()


def test_foundry_embeddings_order_usage_dimensions_and_budget():
    seen = {}

    def create(**kwargs):
        seen.update(kwargs)
        return SimpleNamespace(
            data=[
                SimpleNamespace(index=1, embedding=[0, 1, 0]),
                SimpleNamespace(index=0, embedding=[1, 0, 0]),
            ],
            usage=SimpleNamespace(total_tokens=10),
        )

    profile = EmbeddingProfile("foundry", "text-embedding-3-small", "1", 3)
    provider = FoundryEmbeddingModel(
        profile,
        client=SimpleNamespace(embeddings=SimpleNamespace(create=create)),
        deployment="media-assistant-embedding",
    )
    result = provider.embed(["first", "second"])
    assert result.vectors == [[1, 0, 0], [0, 1, 0]]
    assert provider.calls == 1 and provider.input_tokens == 10
    assert seen["model"] == "media-assistant-embedding" and seen["dimensions"] == 3
    provider.budget = Budget(cap_usd=0)
    with pytest.raises(ModelError):
        provider.embed(["blocked"])


def test_budgeted_batches_fit_remaining_bound_without_discarding_work():
    batches = []

    def create(**kwargs):
        texts = kwargs["input"]
        batches.append(texts)
        return SimpleNamespace(
            data=[
                SimpleNamespace(index=i, embedding=[1, 0, 0]) for i in range(len(texts))
            ],
            usage=SimpleNamespace(total_tokens=len(texts)),
        )

    provider = FoundryEmbeddingModel(
        EmbeddingProfile("foundry", "text-embedding-3-small", "1", 3),
        client=SimpleNamespace(embeddings=SimpleNamespace(create=create)),
        deployment="embedding",
        max_tokens_per_session=20,
    )
    provider.input_tokens = 10
    result = list(provider.embed_batches(["abcd", "efgh", "ijkl", "mnop"]))
    assert [offset for offset, _ in result] == [0, 2]
    assert (
        batches == [["abcd", "efgh"], ["ijkl", "mnop"]] and provider.input_tokens == 14
    )


@pytest.mark.parametrize(
    "vector", [[1, 0], [0, 0, 0], [float("nan"), 1, 0], [float("inf"), 1, 0]]
)
def test_invalid_provider_vectors_rejected(vector):
    provider = Embeddings()
    provider._embed = lambda texts: EmbeddingBatch(
        [vector], 1, None, provider.profile.fingerprint
    )
    with pytest.raises(ModelError):
        provider.embed(["input"])


def test_dedup_metadata_content_profile_and_concurrent_updates():
    service = engine()
    initial = source()
    export = knowledge([initial])
    with ThreadPoolExecutor(max_workers=5) as pool:
        stats = list(pool.map(lambda _: service.index(export), range(5)))
    assert sum(s["new_vectors"] for s in stats) == 1
    assert service.embeddings.calls == 1
    metadata = initial.model_copy(update={"title": "New title", "version": "v2"})
    assert service.index(knowledge([metadata]))["reused_vectors"] == 1
    assert service.embeddings.calls == 1
    changed = metadata.model_copy(
        update={"text": "A changed business area definition.", "version": "v3"}
    )
    assert service.index(knowledge([changed]))["new_vectors"] == 1
    service.embeddings = Embeddings(version="2")
    assert service.index(knowledge([changed]))["new_vectors"] == 1


@pytest.mark.parametrize(
    "other", [scope(area="finance"), scope(principal="bob"), scope(tenant="tenant-b")]
)
def test_cross_scope_sources_and_conversations_denied(other):
    service = engine()
    original, _ = service.store.conversation(scope(), None)
    with pytest.raises(PermissionError):
        service.store.conversation(other, original)
    with pytest.raises(PermissionError):
        service.index(knowledge([source(scope=other)]))


def test_shared_product_knowledge_is_allowed_but_foreign_area_is_denied():
    service = engine()
    service.index(knowledge([source(scope=public_scope("product"))]))
    with pytest.raises(PermissionError):
        service.index(knowledge([source(scope=public_scope("finance"))]))


def test_stale_source_never_retrieved_and_filters_are_applied():
    service = engine()
    initial = source()
    service.index(knowledge([initial]))
    current = initial.model_copy(update={"text": "A new definition", "version": "v2"})
    args = (
        scope(),
        [current],
        Filter(),
        "definition",
        [1, 0.2, 0.3],
        service.embeddings.profile.fingerprint,
    )
    assert service.store.candidates(*args) == []
    answer = service.answer(
        Question(question="Explain business areas", context=knowledge().context),
        knowledge(),
        Filter(kinds=["missing"]),
    )
    assert answer.status == "insufficient_evidence"


def test_compact_postgres_results_keep_authorized_current_chunks_and_ranking():
    from demo.assistant.chunking import chunk
    from demo.assistant.retrieval import retrieve

    current = source()
    part = chunk(current)[0]
    row = {
        "id": part.chunk_id,
        "source_id": current.storage_id,
        "version": current.version,
        "content_hash": current.content_hash,
        "distance": 0.1,
    }
    cursor = SimpleNamespace(execute=lambda *args: None, fetchall=lambda: [row])
    store = PostgresStore.__new__(PostgresStore)

    @contextmanager
    def transaction(allowed):
        assert scope().partition in allowed
        yield cursor

    store.transaction = transaction
    args = (scope(), [current], Filter(), "business area", [1, 0, 0], "profile")
    hits = store.candidates(*args)
    assert len(hits) == 1 and hits[0].chunk == part
    assert hits[0].vector is None and hits[0].similarity == pytest.approx(0.9)
    # Scalar database distances and locally computed cosine scores rank alike.
    weaker = source(source_id="other", title="Other", text=current.text)
    weak_part = chunk(weaker)[0]
    old = [Hit(current, part, [1, 0, 0]), Hit(weaker, weak_part, [0, 1, 0])]
    compact = [
        Hit(current, part, similarity=1.0),
        Hit(weaker, weak_part, similarity=0.0),
    ]
    assert [h.chunk.chunk_id for h in retrieve("business area", old, [1, 0, 0])] == [
        h.chunk.chunk_id for h in retrieve("business area", compact, [1, 0, 0])
    ]
    row["version"] = "stale"
    assert store.candidates(*args) == []
    row["version"] = current.version
    row["content_hash"] = "changed"
    assert store.candidates(*args) == []
    row["content_hash"] = current.content_hash
    row["id"] = "obsolete-chunk-format"
    assert store.candidates(*args) == []


def test_observation_date_filters_only_narrow_retrieval():
    from demo.assistant.storage import matches

    item = source(observed_at=datetime(2026, 12, 10, tzinfo=UTC))
    assert matches(item, Filter(observed_after=datetime(2026, 12, 9, tzinfo=UTC)))
    assert not matches(item, Filter(observed_before=datetime(2026, 12, 9, tzinfo=UTC)))
    with pytest.raises(ValidationError):
        Filter(observed_after=datetime(2026, 12, 9))


def test_generic_question_grounded_without_selected_block():
    chat = Chat()
    service = engine(chat)
    result = service.answer(
        Question(question="Explain business areas", context=knowledge().context),
        knowledge(),
    )
    assert result.status == "answered" and len(result.citations) == 1
    assert result.suggested_questions and "English only" in chat.prompts[0][0]


def test_missing_live_context_abstains_without_chat_call():
    chat = Chat()
    result = engine(chat).answer(
        Question(question="What is my run status?", context=knowledge().context),
        knowledge(),
    )
    assert result.status == "needs_context" and not chat.calls


def test_unrelated_live_record_cannot_authorize_a_current_approval_answer():
    chat = Chat()
    export = knowledge(
        live=[source(source_id="live-spec", kind="live_spec", live=True)]
    )
    result = engine(chat).answer(
        Question(question="Is my proposal approved?", context=export.context), export
    )
    assert result.status == "needs_context" and not chat.calls


@pytest.mark.parametrize(
    "bad",
    [
        {
            "status": "answered",
            "text": "This fact is unsupported.",
            "source_ids": ["unknown"],
        },
        {"status": "answered", "text": "தமிழ் பதில்", "source_ids": ["S1"]},
        {
            "status": "answered",
            "text": "Esta es una respuesta sobre los datos.",
            "source_ids": ["S1"],
        },
        {
            "status": "answered",
            "text": "There are 999 business areas.",
            "source_ids": ["S1"],
        },
    ],
)
def test_invalid_citations_language_and_numbers_are_repaired(bad):
    valid = Chat().replies[0]
    chat = Chat([bad, valid])
    result = engine(chat).answer(
        Question(question="Explain business areas", context=knowledge().context),
        knowledge(),
    )
    assert result.status == "answered" and len(chat.calls) == 2


def test_body_path_and_expiry_bound_delegation():
    key = "x" * 40
    token = sign(key, b"body", audience="/v1/index", now=100)
    verify(key, token, b"body", audience="/v1/index", now=101)
    for body, path, instant in [
        (b"tampered", "/v1/index", 101),
        (b"body", "/v1/messages", 101),
        (b"body", "/v1/index", 161),
    ]:
        with pytest.raises(DelegationError):
            verify(key, token, body, audience=path, now=instant)


def test_major_contract_changes_rejected_and_minor_additions_allowed():
    raw = knowledge().model_dump(mode="json")
    raw.update(contract_version="1.2", new_optional_capability=True)
    raw["sources"][0]["new_optional_description"] = "Compatible future source metadata"
    assert Export.model_validate(raw).contract_version == "1.2"
    raw["contract_version"] = "2.0"
    with pytest.raises(ValidationError):
        Export.model_validate(raw)


def test_private_keys_removed_from_export():
    value = sanitized(
        {
            "apiKey": "secret",
            "clientSecret": "secret",
            "AZURE_OPENAI_API_KEY": "secret",
            "items": [{"password": "secret", "input_tokens": 20}],
            "title": "Valid",
        }
    )
    assert value == {"items": [{"input_tokens": 20}], "title": "Valid"}


def test_service_api_requires_signed_exports_and_streams_validated_answer():
    config = Settings({"ASSISTANT_SIGNING_KEY": "x" * 40})
    service = engine()
    with TestClient(create_app(service, config)) as client:
        payload = {
            "request": {
                "question": "Explain business areas",
                "context": knowledge().context.model_dump(),
                "stream": True,
            },
            "knowledge": knowledge().model_dump(mode="json"),
            "filters": {},
        }
        raw = json.dumps(payload).encode()
        assert client.post("/v1/messages", content=raw).status_code == 401
        headers = {
            "X-Assistant-Delegation": sign(config.secret, raw, audience="/v1/messages")
        }
        response = client.post("/v1/messages", content=raw, headers=headers)
        assert response.status_code == 200
        assert (
            "event: progress" in response.text
            and "event: citation" in response.text
            and "event: final" in response.text
        )
        assert client.get("/health").json()["chat_deployment"] == "gradient-gpt-6-1-sol"


def test_suggestions_for_another_business_area_are_forbidden_not_a_server_error():
    config = Settings({"ASSISTANT_SIGNING_KEY": "x" * 40})
    with TestClient(
        create_app(engine(), config), raise_server_exceptions=False
    ) as client:
        raw_export = knowledge().model_dump(mode="json")
        raw_export["context"]["business_area_id"] = "elsewhere"
        raw = json.dumps(raw_export).encode()
        headers = {
            "X-Assistant-Delegation": sign(
                config.secret, raw, audience="/v1/suggestions"
            )
        }
        response = client.post("/v1/suggestions", content=raw, headers=headers)
        assert response.status_code == 403


def test_follow_up_retrieval_uses_current_authorized_question_history(monkeypatch):
    service = engine()
    export = knowledge()
    first = service.answer(
        Question(
            question="Explain business areas and subject areas", context=export.context
        ),
        export,
    )
    seen = []
    original = service.store.candidates

    def candidates(*args, **kwargs):
        seen.append(args[3])
        return original(*args, **kwargs)

    monkeypatch.setattr(service.store, "candidates", candidates)
    service.answer(
        Question(
            question="Explain that more simply",
            context=export.context,
            conversation_id=first.conversation_id,
        ),
        export,
    )
    assert "business areas and subject areas" in seen[-1]
    assert "Explain that more simply" in seen[-1]
    # A revised source invalidates the previous turn; stale history must not widen retrieval.
    export.sources[0].version = "v2"
    service.answer(
        Question(
            question="Explain that more simply",
            context=export.context,
            conversation_id=first.conversation_id,
        ),
        export,
    )
    assert seen[-1] == "Explain that more simply"


def test_fresh_catalog_lexical_match_is_not_displaced_by_indexed_hits():
    from demo.assistant.chunking import chunk
    from demo.assistant.retrieval import retrieve

    fresh = source(
        "Media subject areas include Archive catalogue, Rights and contracts and Audience demand.",
        source_id="fresh-catalog",
        title="Media subject areas",
    )
    hits = [Hit(fresh, chunk(fresh)[0])]
    for index in range(12):
        indexed = source(
            "A subject is a general data concept.",
            source_id=f"indexed-{index}",
            title="General guide",
        )
        hits.append(Hit(indexed, chunk(indexed)[0], similarity=0.9))
    selected = retrieve("Media subject areas", hits, [1.0, 0.2, 0.3])
    assert selected[0].source.source_id == "fresh-catalog"
    assert len({h.chunk.parent_id for h in selected}) == len(selected)


def test_social_reply_can_end_without_generic_follow_up_questions():
    chat = Chat(
        [
            {
                "status": "answered",
                "text": "You are welcome, and I am happy to help.",
                "points": [],
                "source_ids": ["S1"],
                "follow_ups": [],
            }
        ]
    )
    export = knowledge()
    service = engine(chat)
    service.index(export)
    result = service.answer(
        Question(question="Thanks, that helps.", context=export.context), export
    )
    assert result.status == "answered"
    assert result.points == []
    assert result.suggested_questions == []


def test_short_english_data_labels_preserve_grounded_numeric_answer():
    live = source(
        '{"inventory":{"titles":5000}}',
        source_id="selected-data",
        kind="live_dataset",
        live=True,
    )
    export = knowledge(live=[live])
    chat = Chat(
        [
            {
                "status": "answered",
                "text": "The selected dataset has 5,000 titles.",
                "points": ["5,000 titles.", "Number of titles: 5,000."],
                "source_ids": ["S1"],
                "follow_ups": [],
            }
        ]
    )
    result = engine(chat).answer(
        Question(
            question="How many titles are in the selected dataset?",
            context=export.context,
        ),
        export,
    )
    assert result.status == "answered" and result.points == [
        "5,000 titles.",
        "Number of titles: 5,000.",
    ]
    assert len(chat.calls) == 1


def test_optional_non_english_suggestion_does_not_discard_valid_answer():
    value = dict(Chat().replies[0])
    value["follow_ups"] = ["¿Puede mostrarme los datos?"]
    chat = Chat([value])
    export = knowledge()
    result = engine(chat).answer(
        Question(question="Explain business areas", context=export.context), export
    )
    assert result.status == "answered" and result.suggested_questions == []
    assert len(chat.calls) == 1


def test_default_length_repair_keeps_a_concise_grounded_answer():
    long = {
        "status": "answered",
        "text": "Business areas organize related subject areas. " * 20,
        "source_ids": ["S1"],
        "points": [],
        "follow_ups": [],
    }
    chat = Chat([long, Chat().replies[0]])
    export = knowledge()
    result = engine(chat).answer(
        Question(question="Explain business areas simply", context=export.context),
        export,
    )
    assert result.status == "answered" and len(result.text.split()) <= 70
    assert len(chat.calls) == 2
