"""Foundry chat adapters with isolated per-answer budgets and shared transports."""

from __future__ import annotations

from collections.abc import Callable
from copy import copy

from contract.model import Budget, Message, Model, ModelError, OpenAIModel, RawReply


class FoundryDeepSeekModel(OpenAIModel):
    """Use Foundry's Chat Completions API through the existing Model contract."""

    def _send(self, system: str, messages: list[Message], max_tokens: int) -> RawReply:
        conversation = [{"role": m.role, "content": m.content} for m in messages]
        if system:
            conversation.insert(0, {"role": "system", "content": system})
        response = self._client.chat.completions.create(
            model=self.model_id,
            messages=conversation,
            max_tokens=max_tokens,
        )
        if not response.choices or response.usage is None:
            raise ModelError("Foundry DeepSeek returned no accountable completion")
        # Reasoning content is separate provider data, never an answer or citation.
        return RawReply(
            text=response.choices[0].message.content or "",
            input_tokens=int(response.usage.prompt_tokens),
            output_tokens=int(response.usage.completion_tokens),
        )


def shared_transport_factory(template: OpenAIModel) -> Callable[[], Model]:
    def create() -> Model:
        model = copy(template)
        model.calls = []
        model.budget = Budget(cap_usd=template.budget.cap_usd)
        return model

    return create
