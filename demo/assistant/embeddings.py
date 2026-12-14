"""Optional embedding interface; existing completion/block contracts are unchanged.

Provider clients live behind this injected interface, never inside business blocks.
Every document and query must use the same immutable profile fingerprint.
"""

from __future__ import annotations

import hashlib
import json
import math
import threading
from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from contract.model import Budget, ModelError


@dataclass(frozen=True)
class EmbeddingProfile:
    provider: str
    model: str
    version: str
    dimensions: int
    normalization: str = "provider"

    def __post_init__(self) -> None:
        if not self.provider or not self.model or not self.version:
            raise ValueError("Embedding provider, model and version are required")
        if not 1 <= self.dimensions <= 4096:
            raise ValueError("Unsupported embedding dimensions")

    @property
    def fingerprint(self) -> str:
        values = [
            self.provider,
            self.model,
            self.version,
            self.dimensions,
            self.normalization,
        ]
        return hashlib.sha256(json.dumps(values).encode()).hexdigest()


@dataclass(frozen=True)
class EmbeddingBatch:
    vectors: list[list[float]]
    input_tokens: int
    cost_usd: Decimal | None
    profile: str


class EmbeddingModel(ABC):
    """Injected, validated and usage-accounted embedding provider."""

    def __init__(self, profile: EmbeddingProfile) -> None:
        self.profile = profile
        self.calls = 0
        self.input_tokens = 0
        self.dispatches = 0
        self._lock = threading.RLock()

    @abstractmethod
    def _embed(self, texts: list[str]) -> EmbeddingBatch:
        """Implement one provider call without changing input order."""

    def embed(self, texts: list[str]) -> EmbeddingBatch:
        with self._lock:
            return self._checked_embed(texts)

    @property
    def remaining_tokens(self) -> int | None:
        return None

    def embed_batches(
        self, texts: list[str], max_batch_size: int = 64
    ) -> Iterator[tuple[int, EmbeddingBatch]]:
        """Split large jobs to respect both batch size and remaining token bounds."""
        if not 1 <= max_batch_size <= 128:
            raise ValueError("Unsupported embedding batch size")
        offset = 0
        while offset < len(texts):
            end = offset
            size = 0
            remaining = self.remaining_tokens
            while end < len(texts) and end - offset < max_batch_size:
                length = len(texts[end].encode("utf-8"))
                if remaining is not None and size + length > remaining:
                    break
                size += length
                end += 1
            if end == offset:
                raise ModelError(
                    "Embedding session token budget cannot fit the next input"
                )
            yield offset, self.embed(texts[offset:end])
            offset = end

    def _checked_embed(self, texts: list[str]) -> EmbeddingBatch:
        if not texts:
            return EmbeddingBatch([], 0, Decimal(0), self.profile.fingerprint)
        if len(texts) > 128 or any(not t.strip() or len(t) > 24000 for t in texts):
            raise ValueError("Embedding inputs are empty or exceed the batch limit")
        self.dispatches += 1
        result = self._embed(texts)
        if (
            result.profile != self.profile.fingerprint
            or len(result.vectors) != len(texts)
            or result.input_tokens < 0
        ):
            raise ModelError("Embedding response profile, size or usage is invalid")
        for vector in result.vectors:
            if (
                len(vector) != self.profile.dimensions
                or any(not math.isfinite(v) for v in vector)
                or not any(v != 0 for v in vector)
            ):
                raise ModelError("Embedding response contains an invalid vector")
        self.calls += 1
        self.input_tokens += result.input_tokens
        return result


class FoundryEmbeddingModel(EmbeddingModel):
    """Azure OpenAI embeddings with explicit version/dimension and usage budget."""

    def __init__(
        self,
        profile: EmbeddingProfile,
        *,
        client: Any,
        deployment: str,
        budget: Budget | None = None,
        price_per_million_tokens: Decimal | None = None,
        max_tokens_per_session: int = 250000,
    ) -> None:
        super().__init__(profile)
        if profile.provider != "foundry" or not deployment:
            raise ValueError("A Foundry profile and deployment are required")
        self.client = client
        self.deployment = deployment
        self.budget = budget or Budget(cap_usd=1.0)
        self.price = price_per_million_tokens
        self.token_limit = max_tokens_per_session

    @property
    def remaining_tokens(self) -> int:
        return max(0, self.token_limit - self.input_tokens)

    def _embed(self, texts: list[str]) -> EmbeddingBatch:
        self.budget.check()
        # A conservative preflight bound prevents a single request bypassing the cap.
        if (
            self.input_tokens + sum(len(t.encode("utf-8")) for t in texts)
            > self.token_limit
        ):
            raise ModelError("Embedding session token budget would be exceeded")
        try:
            response = self.client.embeddings.create(
                model=self.deployment,
                input=texts,
                dimensions=self.profile.dimensions,
                encoding_format="float",
            )
            ordered = sorted(response.data, key=lambda item: item.index)
            if [item.index for item in ordered] != list(range(len(texts))):
                raise ModelError("Embedding response has missing or duplicate indexes")
            tokens = int(response.usage.total_tokens)
            cost = (
                Decimal(tokens) * self.price / Decimal(1000000)
                if self.price is not None
                else None
            )
            if cost is not None:
                self.budget.spent_usd += float(cost)
            return EmbeddingBatch(
                [[float(value) for value in item.embedding] for item in ordered],
                tokens,
                cost,
                self.profile.fingerprint,
            )
        except ModelError:
            raise
        except Exception as exc:
            # Do not expose credentials, endpoint query strings or provider payloads.
            raise ModelError("Foundry embedding request failed") from exc
