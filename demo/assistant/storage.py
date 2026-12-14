"""Isolated storage adapters. In-memory adapters are for explicit tests only."""

from __future__ import annotations

import json
import math
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

from demo.assistant.chunking import Chunk, chunk
from demo.assistant.embeddings import EmbeddingModel
from demo.assistant.models import Filter, Scope, Source, digest


def public_scope(area: str) -> Scope:
    return Scope(
        tenant_id="_product",
        workspace_id="_product",
        business_area_id=area,
        principal_id="*",
    )


def partitions(scope: Scope) -> list[str]:
    return sorted(
        {
            scope.partition,
            public_scope("product").partition,
            public_scope(scope.business_area_id).partition,
        }
    )


def allowed_source(source: Source, scope: Scope) -> bool:
    return source.scope.partition in partitions(scope)


def matches(source: Source, filters: Filter) -> bool:
    if filters.observed_after and source.observed_at < filters.observed_after:
        return False
    if filters.observed_before and source.observed_at > filters.observed_before:
        return False
    return (
        (not filters.kinds or source.kind in filters.kinds)
        and (
            not filters.subject_ids
            or bool(set(filters.subject_ids) & set(source.subject_ids))
        )
        and (
            not filters.resource_ids
            or bool(set(filters.resource_ids) & set(source.resource_ids))
        )
        and (not filters.source_versions or source.version in filters.source_versions)
    )


@dataclass
class Hit:
    source: Source
    chunk: Chunk
    vector: list[float] | None = None
    score: float = 0.0
    similarity: float | None = None


class Archive(Protocol):
    def put(self, source: Source) -> str: ...


class MemoryArchive:
    """Explicit test fixture; never selected by production settings."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put(self, source: Source) -> str:
        key = source.storage_id + "/" + source.content_hash
        self.objects.setdefault(key, source.model_dump_json().encode())
        return "memory-test://" + key


class BlobArchive:
    def __init__(self, container_client: Any) -> None:
        self.container = container_client

    def put(self, source: Source) -> str:
        from azure.core.exceptions import ResourceExistsError
        from azure.storage.blob import ContentSettings

        # Version references remain separate from the reusable source content.
        key = f"sources/{source.scope.partition}/{source.storage_id}/{source.content_hash}.json"
        body = json.dumps({"text": source.text}, ensure_ascii=False).encode()
        try:
            self.container.upload_blob(
                key,
                body,
                overwrite=False,
                content_settings=ContentSettings(content_type="application/json"),
                metadata={
                    "sha256": digest(body.decode()),
                    "scope": source.scope.partition,
                },
            )
        except ResourceExistsError:
            properties = self.container.get_blob_client(key).get_blob_properties()
            if properties.metadata.get("sha256") != digest(body.decode()):
                raise ValueError("Blob content hash conflict") from None
        manifest = source.model_dump(mode="json", exclude={"text", "observed_at"})
        manifest_key = f"manifests/{source.scope.partition}/{source.storage_id}/{digest(manifest)}.json"
        with suppress(ResourceExistsError):
            self.container.upload_blob(
                manifest_key,
                json.dumps(manifest).encode(),
                overwrite=False,
                content_settings=ContentSettings(content_type="application/json"),
            )
        return key


class MemoryStore:
    """A faithful scoped test double, not a silent substitute for PostgreSQL."""

    def __init__(self) -> None:
        self.sources: dict[str, Source] = {}
        self.rows: dict[str, list[Hit]] = {}
        self.profiles: dict[str, str] = {}
        self.vectors: dict[str, list[float]] = {}
        self.conversations: dict[str, dict[str, Any]] = {}
        self.lock = threading.RLock()

    def index(
        self, source: Source, embedding: EmbeddingModel, archive: Archive
    ) -> dict[str, int]:
        with self.lock:
            before = self.sources.get(source.storage_id)
            if (
                before
                and self.profiles.get(source.storage_id)
                == embedding.profile.fingerprint
                and before.model_dump(exclude={"observed_at"})
                == source.model_dump(exclude={"observed_at"})
            ):
                return {"new_vectors": 0, "reused_vectors": 0, "skipped_sources": 1}
            archive.put(source)
            rows: list[Hit] = []
            stats = {"new_vectors": 0, "reused_vectors": 0, "skipped_sources": 0}
            for part in chunk(source):
                key = digest(
                    [
                        source.scope.partition,
                        embedding.profile.fingerprint,
                        part.input_hash,
                    ]
                )
                if key not in self.vectors:
                    self.vectors[key] = embedding.embed([part.text]).vectors[0]
                    stats["new_vectors"] += 1
                else:
                    stats["reused_vectors"] += 1
                rows.append(Hit(source, part, self.vectors[key]))
            self.sources[source.storage_id] = source
            self.rows[source.storage_id] = rows
            self.profiles[source.storage_id] = embedding.profile.fingerprint
            return stats

    def candidates(
        self,
        scope: Scope,
        sources: list[Source],
        filters: Filter,
        query: str,
        vector: list[float] | None,
        profile: str,
    ) -> list[Hit]:
        result: list[Hit] = []
        for current in sources:
            saved = self.sources.get(current.storage_id)
            if (
                allowed_source(current, scope)
                and matches(current, filters)
                and saved
                and saved.version == current.version
                and saved.content_hash == current.content_hash
                and self.profiles.get(current.storage_id) == profile
            ):
                result.extend(self.rows.get(current.storage_id, []))
        return result

    def conversation(
        self, scope: Scope, ident: str | None
    ) -> tuple[str, list[dict[str, Any]]]:
        with self.lock:
            if ident:
                value = self.conversations.get(ident)
                if not value or value["partition"] != scope.partition:
                    raise PermissionError("Conversation not found")
            else:
                ident = uuid.uuid4().hex
                self.conversations[ident] = {
                    "partition": scope.partition,
                    "messages": [],
                    "updated": datetime.now(UTC),
                }
            return ident, list(self.conversations[ident]["messages"][-8:])

    def append(self, scope: Scope, ident: str, message: dict[str, Any]) -> None:
        with self.lock:
            self.conversation(scope, ident)
            self.conversations[ident]["messages"].append(message)
            self.conversations[ident]["updated"] = datetime.now(UTC)

    def forget(self, scope: Scope, ident: str) -> None:
        with self.lock:
            self.conversation(scope, ident)
            del self.conversations[ident]

    def create_with_message(self, scope: Scope, message: dict[str, Any]) -> str:
        with self.lock:
            ident = uuid.uuid4().hex
            self.conversations[ident] = {
                "partition": scope.partition,
                "messages": [message],
                "updated": datetime.now(UTC),
            }
            return ident

    def history(
        self, scope: Scope, ident: str | None, offset: int = 0
    ) -> dict[str, Any]:
        with self.lock:
            if ident is not None:
                row = self.conversations.get(ident)
                if row is None or row["partition"] != scope.partition:
                    raise PermissionError("Conversation not found")
                return {"messages": list(row["messages"])}
            rows = sorted(
                (
                    (key, row)
                    for key, row in self.conversations.items()
                    if row["partition"] == scope.partition and row["messages"]
                ),
                key=lambda item: (item[1]["updated"], item[0]),
                reverse=True,
            )[offset : offset + 21]
            return {
                "conversations": [
                    {"id": key, "title": row["messages"][0]["question"][:160], "updated": row["updated"]}
                    for key, row in rows[:20]
                ],
                "next_offset": offset + 20 if len(rows) > 20 else None,
            }


class PostgresStore:
    def __init__(self, dsn: str) -> None:
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool

        self.dsn = dsn
        self.pool = ConnectionPool(
            dsn,
            min_size=1,
            max_size=4,
            timeout=8,
            open=False,
            kwargs={"connect_timeout": 8, "autocommit": True, "row_factory": dict_row},
        )
        self.pool.open()

    def close(self) -> None:
        self.pool.close()

    @contextmanager
    def transaction(self, allowed: list[str]) -> Iterator[Any]:
        with (
            self.pool.connection() as connection,
            connection.pipeline(),
            connection.cursor() as cursor,
        ):
            # Queue BEGIN/scope/query together. The pool's connection context
            # rolls back on any exception, including errors raised while the
            # pipeline flushes. Successful exit flushes COMMIT before reuse.
            cursor.execute("BEGIN", prepare=False)
            cursor.execute(
                "SELECT set_config('assistant.partitions', %s, true)",
                (json.dumps(allowed),),
            )
            yield cursor
            cursor.execute("COMMIT", prepare=False)

    def initialize(self) -> None:
        with self.transaction([]) as cursor:
            cursor.execute(
                "SELECT rolsuper,rolbypassrls FROM pg_roles WHERE rolname=current_user"
            )
            role = cursor.fetchone()
            if role["rolsuper"] or role["rolbypassrls"]:
                raise ValueError(
                    "Assistant database role must not bypass row-level security"
                )
            cursor.execute("SELECT 1 FROM pg_extension WHERE extname='vector'")
            if cursor.fetchone() is None:
                raise ValueError(
                    "PostgreSQL vector extension must be enabled by the administrator"
                )
            cursor.execute(
                "SELECT c.relname AS tablename,c.relrowsecurity,c.relforcerowsecurity "
                "FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
                "WHERE n.nspname='assistant' AND c.relkind='r'"
            )
            tables = {
                row["tablename"]: row["relrowsecurity"] and row["relforcerowsecurity"]
                for row in cursor.fetchall()
            }
            if not all(
                tables.get(name)
                for name in ["sources", "embeddings", "chunks", "conversations"]
            ):
                raise ValueError(
                    "Run the assistant database migration before starting the service"
                )

    def _embeddings(
        self, source: Source, parts: list[Chunk], provider: EmbeddingModel
    ) -> tuple[dict[str, str], int]:
        import psycopg
        from psycopg.rows import dict_row

        keys = {
            part.chunk_id: digest(
                [source.scope.partition, provider.profile.fingerprint, part.input_hash]
            )
            for part in parts
        }
        unique = {keys[part.chunk_id]: part for part in parts}
        items = list(unique.items())
        created = 0
        for offset in range(0, len(items), 64):
            group = dict(items[offset : offset + 64])
            locks = sorted({int(key[:15], 16) for key in group})
            # Sorted session locks prevent duplicate work and cross-worker deadlocks.
            with psycopg.connect(
                self.dsn, connect_timeout=8, autocommit=True, row_factory=dict_row
            ) as connection:
                connection.execute(
                    "SELECT set_config('assistant.partitions',%s,false)",
                    (json.dumps([source.scope.partition]),),
                )
                connection.execute(
                    "SELECT pg_advisory_lock(v) FROM unnest(%s::bigint[]) AS t(v) ORDER BY v",
                    (locks,),
                ).fetchall()
                try:
                    cached = {
                        r["id"]
                        for r in connection.execute(
                            "SELECT id FROM assistant.embeddings WHERE id=ANY(%s)",
                            (list(group),),
                        ).fetchall()
                    }
                    missing = [key for key in group if key not in cached]
                    if not missing:
                        continue
                    for batch_offset, batch in provider.embed_batches(
                        [group[key].text for key in missing]
                    ):
                        selected = missing[
                            batch_offset : batch_offset + len(batch.vectors)
                        ]
                        count = len(selected)
                        allocated_cost = (
                            batch.cost_usd / count
                            if batch.cost_usd is not None
                            else None
                        )
                        values = []
                        for index, key in enumerate(selected):
                            cost = (
                                (
                                    batch.cost_usd - allocated_cost * (count - 1)
                                    if index == count - 1
                                    else allocated_cost
                                )
                                if allocated_cost is not None
                                else None
                            )
                            tokens = batch.input_tokens // count + int(
                                index < batch.input_tokens % count
                            )
                            values.append(
                                (
                                    key,
                                    source.scope.partition,
                                    provider.profile.fingerprint,
                                    group[key].input_hash,
                                    provider.profile.dimensions,
                                    json.dumps(batch.vectors[index]),
                                    tokens,
                                    cost,
                                )
                            )
                        with connection.transaction(), connection.cursor() as cursor:
                            cursor.executemany(
                                "INSERT INTO assistant.embeddings(id,partition,profile,input_hash,dimensions,embedding,input_tokens,cost_usd) "
                                "VALUES(%s,%s,%s,%s,%s,%s::vector,%s,%s) ON CONFLICT(id) DO NOTHING",
                                values,
                            )
                        created += count
                finally:
                    connection.execute(
                        "SELECT pg_advisory_unlock(v) FROM unnest(%s::bigint[]) AS t(v)",
                        (locks,),
                    ).fetchall()
        return keys, created

    def unchanged(self, sources: list[Source], profile: str) -> set[str]:
        if not sources:
            return set()
        with self.transaction(sorted({s.scope.partition for s in sources})) as cursor:
            cursor.execute(
                "SELECT id,payload,profile FROM assistant.sources WHERE id=ANY(%s)",
                ([s.storage_id for s in sources],),
            )
            saved = {row["id"]: row for row in cursor.fetchall()}
        return {
            s.storage_id
            for s in sources
            if (row := saved.get(s.storage_id))
            and row["profile"] == profile
            and Source.model_validate(row["payload"]).model_dump(
                exclude={"observed_at"}
            )
            == s.model_dump(exclude={"observed_at"})
        }

    def index_many(
        self, sources: list[Source], embedding: EmbeddingModel, archive: Archive
    ) -> dict[str, int]:
        if not sources:
            return {"new_vectors": 0, "reused_vectors": 0, "skipped_sources": 0}
        # Archive before embedding. Batch across resources within each partition,
        # preserving scope-specific deduplication and reducing private-network trips.
        blobs = {s.storage_id: archive.put(s) for s in sources}
        pieces = {s.storage_id: chunk(s) for s in sources}
        groups: dict[str, list[Source]] = {}
        for item in sources:
            groups.setdefault(item.scope.partition, []).append(item)
        keys: dict[str, str] = {}
        created = 0
        total = 0
        for group in groups.values():
            parts = [part for item in group for part in pieces[item.storage_id]]
            mapping, count = self._embeddings(group[0], parts, embedding)
            keys.update(mapping)
            created += count
            total += len(parts)
        with self.transaction(sorted(groups)) as cursor:
            cursor.executemany(
                "INSERT INTO assistant.sources(id,partition,version,content_hash,payload,blob_key,profile) VALUES(%s,%s,%s,%s,%s::jsonb,%s,%s) "
                "ON CONFLICT(id) DO UPDATE SET version=excluded.version,content_hash=excluded.content_hash,payload=excluded.payload,blob_key=excluded.blob_key,profile=excluded.profile,updated=now()",
                [
                    (
                        s.storage_id,
                        s.scope.partition,
                        s.version,
                        s.content_hash,
                        s.model_dump_json(),
                        blobs[s.storage_id],
                        embedding.profile.fingerprint,
                    )
                    for s in sources
                ],
            )
            cursor.execute(
                "DELETE FROM assistant.chunks WHERE source_id=ANY(%s)",
                ([s.storage_id for s in sources],),
            )
            cursor.executemany(
                "INSERT INTO assistant.chunks(id,partition,source_id,parent_id,text,parent_text,embedding_id) VALUES(%s,%s,%s,%s,%s,%s,%s)",
                [
                    (
                        part.chunk_id,
                        s.scope.partition,
                        s.storage_id,
                        part.parent_id,
                        part.text,
                        part.parent_text,
                        keys[part.chunk_id],
                    )
                    for s in sources
                    for part in pieces[s.storage_id]
                ],
            )
        return {
            "new_vectors": created,
            "reused_vectors": total - created,
            "skipped_sources": 0,
        }

    def index(
        self, source: Source, embedding: EmbeddingModel, archive: Archive
    ) -> dict[str, int]:
        if source.storage_id in self.unchanged([source], embedding.profile.fingerprint):
            return {"new_vectors": 0, "reused_vectors": 0, "skipped_sources": 1}
        return self.index_many([source], embedding, archive)

    def candidates(
        self,
        scope: Scope,
        sources: list[Source],
        filters: Filter,
        query: str,
        vector: list[float] | None,
        profile: str,
    ) -> list[Hit]:
        authorized = {
            s.storage_id: s
            for s in sources
            if allowed_source(s, scope) and matches(s, filters)
        }
        if not authorized:
            return []
        # Rank on the database; transfer identifiers and scores, not repeated source
        # JSON, parent text or 1536-dimensional vectors over the network.
        query_sql = (
            "WITH eligible AS MATERIALIZED ("
            "SELECT c.id,c.source_id,s.version,s.content_hash,"
            "ts_rank_cd(c.search,websearch_to_tsquery('english',%s)) AS lexical,"
            "e.embedding <=> %s::vector AS distance FROM assistant.chunks c "
            "JOIN assistant.sources s ON s.id=c.source_id AND s.partition=c.partition "
            "JOIN assistant.embeddings e ON e.id=c.embedding_id AND e.partition=c.partition "
            "WHERE s.id=ANY(%s) AND e.profile=%s), ranked AS ("
            "(SELECT * FROM eligible ORDER BY lexical DESC,id LIMIT 100) UNION ALL "
            "(SELECT * FROM eligible WHERE distance IS NOT NULL ORDER BY distance,id LIMIT 60)) "
            "SELECT DISTINCT ON(id) id,source_id,version,content_hash,distance FROM ranked ORDER BY id"
        )
        with self.transaction(partitions(scope)) as cursor:
            cursor.execute(
                query_sql,
                (
                    query,
                    json.dumps(vector) if vector is not None else None,
                    list(authorized),
                    profile,
                ),
            )
            rows = list(cursor.fetchall())
        result: dict[str, Hit] = {}
        pieces: dict[str, dict[str, Chunk]] = {}
        for row in rows:
            current = authorized[row["source_id"]]
            if (
                row["version"] != current.version
                or row["content_hash"] != current.content_hash
            ):
                continue
            if current.storage_id not in pieces:
                pieces[current.storage_id] = {p.chunk_id: p for p in chunk(current)}
            part = pieces[current.storage_id].get(row["id"])
            # A changed chunking implementation cannot silently reuse old chunks.
            if part is None:
                continue
            result[part.chunk_id] = Hit(
                current,
                part,
                similarity=1 - row["distance"] if row["distance"] is not None else None,
            )
        return list(result.values())

    def conversation(
        self, scope: Scope, ident: str | None
    ) -> tuple[str, list[dict[str, Any]]]:
        with self.transaction([scope.partition]) as cursor:
            if ident is None:
                ident = uuid.uuid4().hex
                cursor.execute(
                    "INSERT INTO assistant.conversations(id,partition) VALUES(%s,%s) RETURNING messages",
                    (ident, scope.partition),
                )
            else:
                cursor.execute(
                    "SELECT messages FROM assistant.conversations WHERE id=%s AND partition=%s",
                    (ident, scope.partition),
                )
            row = cursor.fetchone()
            if row is None:
                raise PermissionError("Conversation not found")
            return ident, row["messages"][-8:]

    def append(self, scope: Scope, ident: str, message: dict[str, Any]) -> None:
        with self.transaction([scope.partition]) as cursor:
            cursor.execute(
                "UPDATE assistant.conversations SET messages=messages || %s::jsonb,updated=now() WHERE id=%s AND partition=%s RETURNING id",
                (json.dumps([message]), ident, scope.partition),
            )
            if cursor.fetchone() is None:
                raise PermissionError("Conversation not found")

    def history(
        self, scope: Scope, ident: str | None, offset: int = 0
    ) -> dict[str, Any]:
        with self.transaction([scope.partition]) as cursor:
            if ident is not None:
                cursor.execute(
                    "SELECT messages FROM assistant.conversations WHERE id=%s AND partition=%s",
                    (ident, scope.partition),
                )
                row = cursor.fetchone()
                if row is None:
                    raise PermissionError("Conversation not found")
                return {"messages": row["messages"]}
            cursor.execute(
                "SELECT id,left(messages->0->>'question',160) AS title,updated "
                "FROM assistant.conversations WHERE partition=%s AND messages <> '[]'::jsonb "
                "ORDER BY updated DESC,id DESC LIMIT 21 OFFSET %s",
                (scope.partition, offset),
            )
            rows = cursor.fetchall()
            return {
                "conversations": rows[:20],
                "next_offset": offset + 20 if len(rows) > 20 else None,
            }

    def forget(self, scope: Scope, ident: str) -> None:
        with self.transaction([scope.partition]) as cursor:
            cursor.execute(
                "DELETE FROM assistant.conversations WHERE id=%s AND partition=%s RETURNING id",
                (ident, scope.partition),
            )
            if cursor.fetchone() is None:
                raise PermissionError("Conversation not found")

    def create_with_message(self, scope: Scope, message: dict[str, Any]) -> str:
        ident = uuid.uuid4().hex
        with self.transaction([scope.partition]) as cursor:
            cursor.execute(
                "INSERT INTO assistant.conversations(id,partition,messages) VALUES(%s,%s,%s::jsonb)",
                (ident, scope.partition, json.dumps([message])),
            )
            # Plain INSERT either creates this row or raises at pipeline sync;
            # no read-before-commit round trip is needed for the known UUID.
        return ident


def cosine(a: list[float], b: list[float]) -> float:
    if len(a) != len(b):
        raise ValueError("Cannot mix embedding dimensions")
    divisor = math.sqrt(sum(v * v for v in a) * sum(v * v for v in b))
    return sum(x * y for x, y in zip(a, b, strict=True)) / divisor if divisor else 0.0
