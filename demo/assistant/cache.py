"""Bounded exact-answer reuse, requiring a newly authorized identical snapshot."""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from typing import Any

from demo.assistant.models import Answer, Export, Filter, Question, digest


def effective_history(
    export: Export, history: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    import json

    versions = {s.storage_id: s.version for s in export.sources + export.live_sources}
    safe = [
        {
            k: m[k]
            for k in ("question", "answer", "source_ids", "source_versions", "context_version")
            if k in m
        }
        for m in history
        if set(m.get("source_ids", [])) <= versions.keys()
        and m.get("source_versions")
        and all(versions.get(k) == v for k, v in m["source_versions"].items())
    ][-4:]
    while safe and len(json.dumps(safe)) > 2000:
        safe.pop(0)
    return safe


class AnswerCache:
    def __init__(self, limit: int = 64, ttl: float = 300) -> None:
        self.limit = limit
        self.ttl = ttl
        self.lock = threading.RLock()
        self.entries: OrderedDict[str, tuple[float, Answer]] = OrderedDict()

    def key(
        self,
        question: Question,
        export: Export,
        filters: Filter,
        history: list[dict[str, Any]],
        profile: str,
    ) -> str:
        # Observation-date filtering is itself time-sensitive; retain timestamps
        # for those requests. Other hits rebind citation timestamps from the fresh export.
        exclude = (
            set()
            if filters.observed_after or filters.observed_before
            else {"observed_at"}
        )
        return digest(
            [
                profile,
                question.question,
                export.contract_version,
                export.scope.model_dump(),
                export.context.model_dump(exclude={"context_version"}),
                filters.model_dump(mode="json"),
                history,
                export.capabilities,
                [s.model_dump(mode="json", exclude=exclude) for s in export.sources],
                [
                    s.model_dump(mode="json", exclude=exclude)
                    for s in export.live_sources
                ],
            ]
        )

    def get(self, key: str) -> Answer | None:
        with self.lock:
            entry = self.entries.get(key)
            if entry is None:
                return None
            if time.monotonic() - entry[0] >= self.ttl:
                del self.entries[key]
                return None
            self.entries.move_to_end(key)
            return entry[1].model_copy(deep=True)

    def put(self, key: str, answer: Answer) -> None:
        if answer.status != "answered":
            return
        with self.lock:
            self.entries[key] = (time.monotonic(), answer.model_copy(deep=True))
            self.entries.move_to_end(key)
            while len(self.entries) > self.limit:
                self.entries.popitem(last=False)
