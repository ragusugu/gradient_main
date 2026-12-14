"""Versioned assistant contracts. Client context never grants authorization."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator

CONTRACT_VERSION = "1.0"
PRODUCT_AREA = "product"


def digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode()
    ).hexdigest()


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Scope(Contract):
    tenant_id: str = Field(min_length=1, max_length=100)
    workspace_id: str = Field(min_length=1, max_length=100)
    business_area_id: str = Field(min_length=1, max_length=80)
    principal_id: str = Field(min_length=1, max_length=100)
    identity_mode: Literal["local-demo", "verified"] = "local-demo"

    @property
    def partition(self) -> str:
        return digest(
            [
                self.tenant_id,
                self.workspace_id,
                self.business_area_id,
                self.principal_id,
            ]
        )


class Context(Contract):
    business_area_id: str = "product"
    screen: Literal[
        "setup", "design", "data", "report", "runs", "manage", "general"
    ] = "general"
    subject_ids: list[str] = Field(default_factory=list, max_length=10)
    spec_id: str | None = Field(default=None, max_length=160)
    run_id: str | None = Field(default=None, max_length=160)
    dataset_id: str | None = Field(default=None, max_length=160)
    step_id: str | None = Field(default=None, max_length=160)
    channel_id: str | None = Field(default=None, max_length=160)
    title_id: str | None = Field(default=None, max_length=160)
    territory: str | None = Field(default=None, max_length=20)
    context_version: str = Field(default="1", max_length=100)


class Source(Contract):
    # Trusted export minor versions may add descriptive fields. Scope itself
    # remains strict; authorization changes require an explicit contract change.
    model_config = ConfigDict(extra="ignore")
    source_id: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=300)
    text: str = Field(min_length=1, max_length=1000000)
    version: str = Field(min_length=1, max_length=100)
    kind: str = Field(min_length=1, max_length=60)
    scope: Scope
    subject_ids: list[str] = Field(default_factory=list)
    resource_ids: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    observed_at: AwareDatetime
    uri: str = Field(default="", max_length=500)
    live: bool = False

    @property
    def content_hash(self) -> str:
        return digest(self.text)

    @property
    def storage_id(self) -> str:
        return digest([self.scope.partition, self.source_id])


class Export(BaseModel):
    # Minor additions can be ignored; a changed major version is rejected explicitly.
    model_config = ConfigDict(extra="ignore")
    contract_version: str = CONTRACT_VERSION
    scope: Scope
    context: Context
    sources: list[Source] = Field(default_factory=list, max_length=1000)
    live_sources: list[Source] = Field(default_factory=list, max_length=30)
    capabilities: dict[str, Any] = Field(default_factory=dict)

    @field_validator("contract_version")
    @classmethod
    def supported_major(cls, value: str) -> str:
        if value.split(".")[0] != "1":
            raise ValueError("Unsupported assistant knowledge contract major version")
        return value


class DraftPreview(Contract):
    title: str = Field(default="Current draft", max_length=300)
    nodes: list[dict[str, Any]] = Field(default_factory=list, max_length=100)
    edges: list[dict[str, Any]] = Field(default_factory=list, max_length=200)
    values: dict[str, Any] = Field(default_factory=dict, max_length=50)


class Question(Contract):
    question: str = Field(min_length=1, max_length=4000)
    context: Context = Field(default_factory=Context)
    conversation_id: str | None = Field(default=None, max_length=100)
    stream: bool = False
    preview: DraftPreview | None = None


class HistoryRequest(Contract):
    scope: Scope
    conversation_id: str | None = Field(default=None, max_length=100)
    offset: int = Field(default=0, ge=0)


class Filter(Contract):
    kinds: list[str] = Field(default_factory=list, max_length=10)
    subject_ids: list[str] = Field(default_factory=list, max_length=10)
    resource_ids: list[str] = Field(default_factory=list, max_length=30)
    source_versions: list[str] = Field(default_factory=list, max_length=10)
    observed_after: AwareDatetime | None = None
    observed_before: AwareDatetime | None = None


class GroundedAnswer(Contract):
    status: Literal["answered", "needs_context", "insufficient_evidence"]
    text: str = Field(min_length=1, max_length=12000)
    points: list[str] = Field(default_factory=list, max_length=8)
    source_ids: list[str] = Field(default_factory=list, max_length=12)
    follow_ups: list[str] = Field(default_factory=list, max_length=5)


class Citation(Contract):
    label: str = ""
    source_id: str
    title: str
    version: str
    uri: str
    excerpt: str
    observed_at: datetime
    live: bool


class Answer(Contract):
    contract_version: str = CONTRACT_VERSION
    conversation_id: str
    status: Literal["answered", "needs_context", "insufficient_evidence", "unavailable"]
    text: str
    points: list[str] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    suggested_questions: list[str] = Field(default_factory=list)
    scope: Scope
    context_version: str
    retrieval: dict[str, Any] = Field(default_factory=dict)
    usage: dict[str, Any] = Field(default_factory=dict)
