from datetime import timedelta
from types import SimpleNamespace

import pytest

from contract.model import Budget, OpenAIModel
from demo.assistant.cache import AnswerCache
from demo.assistant.chat import shared_transport_factory
from demo.assistant.models import Filter, Question
from demo.assistant.tests.test_assistant import Chat, engine, knowledge, scope, source
from demo.assistant.tests.test_assistant import no_network as no_network


def ask(service, export, **kwargs):
    return service.answer(
        Question(question="Explain business areas", context=export.context, **kwargs),
        export,
    )


def test_identical_fresh_snapshot_reuses_exact_answer_but_rebinds_context_and_history():
    chat = Chat()
    service = engine(chat)
    first_export = knowledge()
    first = ask(service, first_export)
    second_export = first_export.model_copy(deep=True)
    second_export.context.context_version = "new-selection-token"
    second_export.sources[0].observed_at += timedelta(seconds=1)
    second = ask(service, second_export)
    assert second.usage["answer_cache_hit"] is True
    assert second.usage["model_calls"] == 0 and second.usage["cost_usd"] == 0
    assert second.text == first.text and second.points == first.points
    assert second.context_version == "new-selection-token"
    assert second.conversation_id != first.conversation_id
    assert second.citations[0].observed_at == second_export.sources[0].observed_at
    assert len(chat.calls) == 1 and service.embeddings.calls == 1
    assert (
        service.store.conversations[second.conversation_id]["messages"][0]["answer"]
        == first.text
    )
    # The clone returned to the caller cannot poison subsequent cache hits.
    second.text = "changed by caller"
    assert ask(service, second_export).text == first.text


@pytest.mark.parametrize(
    "change",
    [
        "content",
        "version",
        "authority",
        "added",
        "live",
        "selection",
        "scope",
        "area",
        "tenant",
        "model",
    ],
)
def test_cache_misses_for_changed_authority_resources_live_data_or_scope(change):
    chat = Chat()
    service = engine(chat)
    export = knowledge()
    ask(service, export)
    changed = export.model_copy(deep=True)
    if change == "content":
        changed.sources[0].text += " This is a revised business definition."
    elif change == "version":
        changed.sources[0].version = "v2"
    elif change == "authority":
        changed.sources[0].metadata["authority"] = "A revised authority label"
    elif change == "added":
        changed.sources.append(source(source_id="new"))
    elif change == "live":
        changed.live_sources.append(source(source_id="current", live=True))
    elif change == "selection":
        changed.context.step_id = "another-step"
    elif change == "scope":
        changed.scope = scope(principal="bob")
        changed.sources[0].scope = changed.scope
    elif change == "area":
        changed.scope = scope(area="finance")
        changed.context.business_area_id = "finance"
        changed.sources[0].scope = changed.scope
    elif change == "tenant":
        changed.scope = scope(tenant="tenant-b")
        changed.sources[0].scope = changed.scope
    elif change == "model":
        service.model_factory = lambda: chat
    result = ask(service, changed)
    assert result.usage["answer_cache_hit"] is False
    assert len(chat.calls) == 2


def test_cache_does_not_bypass_history_filter_revocation_or_conversation_ownership():
    chat = Chat()
    service = engine(chat)
    export = knowledge()
    original = ask(service, export)
    follow_up = ask(service, export, conversation_id=original.conversation_id)
    assert follow_up.usage["answer_cache_hit"] is False
    filtered = service.answer(
        Question(question="Explain business areas", context=export.context),
        export,
        Filter(kinds=["not-permitted"]),
    )
    assert filtered.status == "insufficient_evidence"
    removed = export.model_copy(update={"sources": []})
    assert ask(service, removed).status == "insufficient_evidence"
    foreign, _ = service.store.conversation(scope(principal="bob"), None)
    with pytest.raises(PermissionError):
        ask(service, export, conversation_id=foreign)


def test_cache_ttl_limit_and_abstention_are_enforced(monkeypatch):
    service = engine()
    answer = ask(service, knowledge())
    cache = AnswerCache(limit=1, ttl=10)
    clock = [100.0]
    monkeypatch.setattr("demo.assistant.cache.time.monotonic", lambda: clock[0])
    cache.put("one", answer)
    cache.put("two", answer)
    assert cache.get("one") is None and cache.get("two") is not None
    clock[0] += 10
    assert cache.get("two") is None
    cache.put("unavailable", answer.model_copy(update={"status": "unavailable"}))
    assert cache.get("unavailable") is None


def test_observation_filters_include_fresh_timestamps_in_cache_identity():
    service = engine()
    export = knowledge()
    question = Question(question="Explain business areas", context=export.context)
    filters = Filter(
        observed_after=export.sources[0].observed_at - timedelta(seconds=1)
    )
    original = service.answers.key(question, export, filters, [], "profile")
    export.sources[0].observed_at += timedelta(seconds=2)
    assert service.answers.key(question, export, filters, [], "profile") != original


def test_shared_gpt_transport_preserves_request_parameters_and_separate_budgets():
    sent = []

    def create(**request):
        sent.append(request)
        return SimpleNamespace(
            output_text="A grounded English answer.",
            usage=SimpleNamespace(input_tokens=100, output_tokens=10),
        )

    client = SimpleNamespace(responses=SimpleNamespace(create=create))
    template = OpenAIModel(
        "configured-gpt",
        client=client,
        provider="azure",
        budget=Budget(0.25),
        price_in_per_mtok=1,
        price_out_per_mtok=2,
    )
    factory = shared_transport_factory(template)
    first, second = factory(), factory()
    first.complete([{"role": "user", "content": "Question"}], max_tokens=1800)
    second.complete([{"role": "user", "content": "Question"}], max_tokens=1800)
    assert first._client is second._client is client
    assert (
        first.calls is not second.calls and len(first.calls) == len(second.calls) == 1
    )
    assert first.budget is not second.budget and template.budget.spent_usd == 0
    assert sent[0] == sent[1]
    assert sent[0]["max_output_tokens"] == 1800
    assert "reasoning" not in sent[0] and "service_tier" not in sent[0]
