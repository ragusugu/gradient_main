"""Explicit infrastructure configuration; no production in-memory fallback."""

from __future__ import annotations

import os
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from contract.model import (
    Budget,
    Model,
    ModelError,
    OpenAIModel,
    azure_base_url,
    make_model,
)
from demo.assistant.chat import FoundryDeepSeekModel, shared_transport_factory
from demo.assistant.embeddings import EmbeddingProfile, FoundryEmbeddingModel
from demo.assistant.service import AssistantService
from demo.assistant.storage import BlobArchive, PostgresStore


@dataclass
class Settings:
    values: dict[str, str]

    @classmethod
    def load(cls, root: Path | None = None) -> Settings:
        from dotenv import dotenv_values

        folder = root or Path(__file__).resolve().parents[2]
        values = {
            k: v for k, v in dotenv_values(folder / ".env").items() if v is not None
        }
        values.update(os.environ)
        return cls(values)

    @property
    def secret(self) -> str:
        return self.values.get("ASSISTANT_SIGNING_KEY", "")

    @property
    def service_url(self) -> str:
        return self.values.get("ASSISTANT_SERVICE_URL", "http://127.0.0.1:8020").rstrip(
            "/"
        )

    def missing(self) -> list[str]:
        required = [
            "ASSISTANT_SIGNING_KEY",
            "ASSISTANT_BLOB_ACCOUNT_URL",
            "ASSISTANT_EMBEDDING_DEPLOYMENT",
        ]
        absent = [name for name in required if not self.values.get(name)]
        if not self.values.get("ASSISTANT_DATABASE_URL"):
            absent.append("ASSISTANT_DATABASE_URL")
        if len(self.secret) < 32 and "ASSISTANT_SIGNING_KEY" not in absent:
            absent.append("ASSISTANT_SIGNING_KEY (minimum 32 characters)")
        return absent

    def chat_model(self) -> Model | None:
        values = dict(self.values)
        backend = values.get("ASSISTANT_CHAT_BACKEND", "foundry-gpt").strip()
        if backend not in {"foundry-gpt", "foundry-deepseek"}:
            raise ValueError("Unsupported assistant Foundry chat backend")
        deployment = values.get(
            "ASSISTANT_CHAT_DEPLOYMENT",
            "DeepSeek-V4.1-Flash-1017"
            if backend == "foundry-deepseek"
            else "gradient-gpt-6-1-sol",
        ).strip()
        if backend == "foundry-gpt" and (
            "gpt" not in deployment.lower() or "deepseek" in deployment.lower()
        ):
            raise ValueError(
                "The assistant requires the configured Foundry GPT deployment"
            )
        if backend == "foundry-deepseek" and "deepseek" not in deployment.lower():
            raise ValueError(
                "The assistant requires the configured Foundry DeepSeek deployment"
            )
        values["MODEL_PROVIDER"] = "azure"
        values["MODEL_ID"] = deployment
        values["MODEL_BUDGET_USD"] = values.get("ASSISTANT_CHAT_BUDGET_USD", "0.25")
        values["MODEL_TIMEOUT_S"] = values.get("ASSISTANT_MODEL_TIMEOUT_S", "45")
        if "ASSISTANT_CHAT_PRICE_PER_MTOK" in values or backend == "foundry-deepseek":
            # Never attribute the GPT/pipeline token price to a different model.
            values["MODEL_PRICE_PER_MTOK"] = values.get(
                "ASSISTANT_CHAT_PRICE_PER_MTOK", ""
            )
        model = make_model(values)
        if backend == "foundry-deepseek" and isinstance(model, OpenAIModel):
            adapted = FoundryDeepSeekModel(
                model.model_id,
                client=model._client,
                provider="azure-deepseek",
                budget=model.budget,
                price_in_per_mtok=model.price_in_per_mtok,
                price_out_per_mtok=model.price_out_per_mtok,
            )
            adapted.price_note = model.price_note.replace(
                "MODEL_PRICE_PER_MTOK", "ASSISTANT_CHAT_PRICE_PER_MTOK"
            )
            return adapted
        return model

    def build(self) -> AssistantService:
        missing = self.missing()
        if missing:
            raise ValueError("Missing assistant configuration: " + ", ".join(missing))
        from azure.identity import AzureCliCredential, ManagedIdentityCredential
        from azure.storage.blob import BlobServiceClient
        from openai import OpenAI

        profile = EmbeddingProfile(
            "foundry",
            "text-embedding-3-small",
            self.values.get("ASSISTANT_EMBEDDING_MODEL_VERSION", "1"),
            int(self.values.get("ASSISTANT_EMBEDDING_DIMENSIONS", "1536")),
        )
        client = OpenAI(
            api_key=self.values["AZURE_OPENAI_API_KEY"],
            base_url=azure_base_url(self.values["AZURE_OPENAI_ENDPOINT"]),
            timeout=45,
            max_retries=1,
        )
        price = self.values.get("ASSISTANT_EMBEDDING_PRICE_PER_MTOK")
        embedding = FoundryEmbeddingModel(
            profile,
            client=client,
            deployment=self.values["ASSISTANT_EMBEDDING_DEPLOYMENT"],
            budget=Budget(
                cap_usd=float(self.values.get("ASSISTANT_EMBEDDING_BUDGET_USD", "1.00"))
            ),
            price_per_million_tokens=Decimal(price) if price else None,
            max_tokens_per_session=int(
                self.values.get("ASSISTANT_EMBEDDING_TOKEN_LIMIT", "250000")
            ),
        )
        credential: Any = (
            ManagedIdentityCredential()
            if self.values.get("ASSISTANT_AZURE_AUTH") == "managed-identity"
            else AzureCliCredential(
                subscription=self.values.get("ASSISTANT_AZURE_SUBSCRIPTION")
            )
        )
        blob = BlobServiceClient(
            self.values["ASSISTANT_BLOB_ACCOUNT_URL"], credential=credential
        )
        archive = BlobArchive(
            blob.get_container_client(
                self.values.get("ASSISTANT_BLOB_CONTAINER", "assistant-knowledge")
            )
        )
        store = PostgresStore(self.values["ASSISTANT_DATABASE_URL"])
        try:
            store.initialize()
        except Exception:
            store.close()
            raise
        model_factory = self.chat_model
        try:
            template = self.chat_model()
            if isinstance(template, OpenAIModel):
                model_factory = shared_transport_factory(template)
        except (ValueError, ModelError):
            # A missing chat configuration still reports a truthful unavailable
            # answer; it never changes provider or weakens retrieval.
            pass
        return AssistantService(store, archive, embedding, model_factory)
