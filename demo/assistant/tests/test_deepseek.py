import json
from types import SimpleNamespace

import pytest

from contract.model import Budget, ModelError, OpenAIModel
from demo.assistant.chat import FoundryDeepSeekModel, shared_transport_factory
from demo.assistant.models import GroundedAnswer
from demo.assistant.settings import Settings
from demo.assistant.tests.test_assistant import no_network as no_network


def client_for(create):
    return SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    )


def test_deepseek_uses_chat_completions_and_keeps_usage_schema_and_reasoning_private():
    sent = []

    def create(**request):
        sent.append(request)
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content=json.dumps(
                            {
                                "status": "answered",
                                "text": "A business area groups related subject areas.",
                                "source_ids": ["S1"],
                            }
                        ),
                        reasoning_content="Provider-internal reasoning must never become the answer.",
                    )
                )
            ],
            usage=SimpleNamespace(prompt_tokens=100, completion_tokens=40),
        )

    model = FoundryDeepSeekModel(
        "DeepSeek-V4.1-Flash-1017",
        client=client_for(create),
        provider="azure-deepseek",
        budget=Budget(0.25),
        price_in_per_mtok=1,
        price_out_per_mtok=2,
    )
    result = model.complete(
        [
            {"role": "system", "content": "English only"},
            {"role": "user", "content": "Question"},
        ],
        schema=GroundedAnswer,
        max_tokens=1800,
    )
    assert result.parsed.source_ids == ["S1"]
    assert "Provider-internal" not in result.text
    assert model.calls[0].input_tokens == 100 and model.calls[0].output_tokens == 40
    assert sent[0]["messages"][0]["role"] == "system"
    assert "English only" in sent[0]["messages"][0]["content"]
    assert sent[0]["max_tokens"] == 1800
    assert "reasoning_effort" not in sent[0] and "temperature" not in sent[0]


def test_explicit_deepseek_profile_uses_only_azure_and_cannot_inherit_gpt_price(
    monkeypatch,
):
    seen = {}
    client = client_for(lambda **kwargs: None)

    def factory(values):
        seen.update(values)
        model = OpenAIModel(
            values["MODEL_ID"], client=client, provider="azure", budget=Budget(0.25)
        )
        model.price_note = "price is an estimate"
        return model

    monkeypatch.setattr("demo.assistant.settings.make_model", factory)
    model = Settings(
        {
            "ASSISTANT_CHAT_BACKEND": "foundry-deepseek",
            "MODEL_PROVIDER": "foundry",
            "MODEL_ID": "wrong-model",
            "MODEL_PRICE_PER_MTOK": "100,200",
        }
    ).chat_model()
    assert isinstance(model, FoundryDeepSeekModel)
    assert model.model_id == "DeepSeek-V4.1-Flash-1017" and model._client is client
    assert (
        model.provider == "azure-deepseek"
        and model.price_note == "price is an estimate"
    )
    assert seen["MODEL_PROVIDER"] == "azure" and seen["MODEL_PRICE_PER_MTOK"] == ""
    first, second = shared_transport_factory(model)(), shared_transport_factory(model)()
    assert isinstance(first, FoundryDeepSeekModel) and first._client is second._client
    assert first.budget is not second.budget and first.calls is not second.calls


@pytest.mark.parametrize(
    "backend,deployment",
    [
        ("local", "DeepSeek-V4.1-Flash-1017"),
        ("foundry-deepseek", "gradient-gpt-6-1-sol"),
    ],
)
def test_wrong_deepseek_configuration_fails_closed(backend, deployment):
    with pytest.raises(ValueError):
        Settings(
            {"ASSISTANT_CHAT_BACKEND": backend, "ASSISTANT_CHAT_DEPLOYMENT": deployment}
        ).chat_model()


def test_deepseek_empty_response_without_usage_fails_instead_of_fabricating_answer():
    model = FoundryDeepSeekModel(
        "DeepSeek",
        client=client_for(lambda **kwargs: SimpleNamespace(choices=[], usage=None)),
    )
    with pytest.raises(ModelError, match="accountable completion"):
        model.complete([{"role": "user", "content": "Question"}])
