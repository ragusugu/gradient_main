import pytest

from demo.assistant.models import Question
from demo.assistant.retrieval import needs_live_facts
from demo.assistant.tests.test_assistant import Chat, engine, knowledge, source
from demo.assistant.tests.test_assistant import no_network as no_network


@pytest.mark.parametrize(
    "question",
    [
        "Does the current Assistant use Foundry RAG and a language model?",
        "Is the current Assistant a local keyword-only guide?",
        "Is the current Assistant read-only or can it apply workflow edits or approvals?",
    ],
)
def test_current_assistant_capability_question_does_not_require_business_selection(
    question,
):
    assert needs_live_facts(question) is False


@pytest.mark.parametrize(
    "question",
    [
        "Can the current RAG assistant show my run status?",
        "Does the language model assistant know the actual revenue?",
        "Can the RAG assistant tell me how many dataset rows there are?",
        "What is the latest KPI report in the language model assistant?",
        "Is my proposal approved in the current RAG assistant?",
    ],
)
def test_business_facts_still_require_live_evidence(question):
    assert needs_live_facts(question) is True


def test_generic_current_assistant_question_is_grounded_without_live_business_records():
    chat = Chat(
        [
            {
                "status": "answered",
                "text": "The Assistant uses Foundry RAG to retrieve authorized product knowledge. Its language model generates English answers with citations.",
                "source_ids": ["S1"],
            }
        ]
    )
    service = engine(chat)
    export = knowledge(
        [
            source(
                text="The current Assistant uses Foundry RAG and a language model to explain authorized product knowledge."
            )
        ]
    )
    result = service.answer(
        Question(
            question="Does the current Assistant use Foundry RAG and a language model?",
            context=export.context,
        ),
        export,
    )
    assert not export.live_sources
    assert result.status == "answered" and len(chat.calls) == 1
