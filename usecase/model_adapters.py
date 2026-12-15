"""Project model adapters built on the unchanged starter Model interface."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from contract.model import (
    DEFAULT_BUDGET_USD,
    DEFAULT_TIMEOUT_S,
    PRICES_PER_MTOK,
    UNKNOWN_PRICE_PER_MTOK,
    Budget,
    BudgetExceeded,
    Message,
    Model,
    ModelError,
    RawReply,
)
from contract.model import (
    make_model as make_contract_model,
)


class BedrockConverseModel(Model):
    """AWS Converse adapter for a verified Bedrock model or inference profile.

    The operator supplies the exact model ID. This adapter does not assume that a
    requested model brand exists in an account, and never substitutes a model.
    """

    provider = "bedrock-converse"

    def __init__(
        self,
        model_id: str,
        *,
        client: Any = None,
        aws_profile: str | None = None,
        aws_region: str = "us-east-1",
        timeout_s: float = 30.0,
        **kwargs: Any,
    ) -> None:
        super().__init__(model_id, **kwargs)
        if client is None:
            import importlib

            try:
                boto3 = importlib.import_module("boto3")
                config = importlib.import_module("botocore.config").Config(
                    connect_timeout=min(timeout_s, 10),
                    read_timeout=timeout_s,
                    retries={"max_attempts": 1, "mode": "standard"},
                )
                client = boto3.Session(profile_name=aws_profile).client(
                    "bedrock-runtime", region_name=aws_region, config=config
                )
            except Exception as exc:
                raise ModelError(
                    f"AWS model client is unavailable: {type(exc).__name__}"
                ) from exc
        self._client: Any = client

    def _send(self, system: str, messages: list[Message], max_tokens: int) -> RawReply:
        request: dict[str, Any] = {
            "modelId": self.model_id,
            "messages": [
                {"role": m.role, "content": [{"text": m.content}]} for m in messages
            ],
            "inferenceConfig": {"maxTokens": max_tokens},
        }
        if system:
            request["system"] = [{"text": system}]
        try:
            response = self._client.converse(**request)
        except Exception as exc:
            raise ModelError(f"AWS model request failed: {type(exc).__name__}") from exc
        if response.get("stopReason") in {
            "guardrail_intervened",
            "content_filtered",
            "refusal",
        }:
            raise ModelError("AWS model declined this request")
        text = "".join(
            p["text"] for p in response["output"]["message"]["content"] if "text" in p
        )
        usage = response["usage"]
        return RawReply(
            text=text,
            input_tokens=int(usage["inputTokens"]),
            output_tokens=int(usage["outputTokens"]),
        )


def make_model(env: Mapping[str, str] | None = None) -> Model | None:
    """Delegate starter providers; handle project-specific Converse outside contract/."""
    values = os.environ if env is None else env
    provider = values.get("MODEL_PROVIDER", "").strip().lower()
    if provider != "bedrock-converse":
        return make_contract_model(values)
    model_id = values.get("MODEL_ID", "").strip()
    if not model_id:
        raise ModelError("bedrock-converse needs MODEL_ID")
    budget_text = values.get("MODEL_BUDGET_USD", "").strip()
    timeout_text = values.get("MODEL_TIMEOUT_S", "").strip()
    price_text = values.get("MODEL_PRICE_PER_MTOK", "").strip()
    note = ""
    if price_text:
        price_in, price_out = (float(x) for x in price_text.split(","))
    elif model_id in PRICES_PER_MTOK:
        price_in, price_out = PRICES_PER_MTOK[model_id]
    else:
        price_in, price_out = UNKNOWN_PRICE_PER_MTOK
        note = (
            f"price for {model_id} is not set; counting USD {price_in}/{price_out} "
            "per million tokens. Set MODEL_PRICE_PER_MTOK=in,out to correct it."
        )
    model = BedrockConverseModel(
        model_id,
        aws_profile=values.get("AWS_PROFILE", "").strip() or None,
        aws_region=values.get("AWS_REGION", "").strip() or "us-east-1",
        timeout_s=float(timeout_text) if timeout_text else DEFAULT_TIMEOUT_S,
        budget=Budget(
            cap_usd=float(budget_text) if budget_text else DEFAULT_BUDGET_USD
        ),
        price_in_per_mtok=price_in,
        price_out_per_mtok=price_out,
    )
    model.price_note = note
    return model


@dataclass
class StepBudget(Budget):
    """The run's budget plus a cap on the model calls one step may make (a step past it falls back to its rules)."""

    start: int = 0
    max_calls: int = 10**9
    calls: list[Any] = field(
        default_factory=list, repr=False
    )  # the model's own list of calls

    def begin_step(self, max_calls: int) -> None:
        self.start, self.max_calls = len(self.calls), max_calls

    def check(self) -> None:
        if len(self.calls) - self.start >= self.max_calls:
            raise BudgetExceeded(
                f"call cap reached: {self.max_calls} model calls for this step"
            )
        super().check()


def cap_calls(model: Model) -> None:
    """Swap the model's budget for one that also counts calls per step; the spending so far carries over."""
    old = model.budget
    model.budget = StepBudget(
        cap_usd=old.cap_usd, spent_usd=old.spent_usd, calls=model.calls
    )
