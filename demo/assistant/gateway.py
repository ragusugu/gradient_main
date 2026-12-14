"""Product-side adapter. Existing UI and business endpoints are not redesigned."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable
from contextlib import nullcontext
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlencode

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import Field

from demo.assistant.catalog import (
    export_context,
    principal,
    registry,
    resource_record,
    sanitized,
    source,
)
from demo.assistant.models import (
    Context,
    Contract,
    DraftPreview,
    Filter,
    HistoryRequest,
    Question,
    Scope,
    digest,
)
from demo.assistant.security import DelegationError, sign, verify
from demo.assistant.settings import Settings


class MessageRequest(Question):
    filters: Filter = Field(default_factory=Filter)


class InternalExport(Contract):
    owner_email: str
    context: Context


class InternalResource(Contract):
    owner_email: str
    kind: str
    resource_id: str
    content_hash: str


class Acknowledge(Contract):
    entries: list[dict[str, str]] = Field(max_length=100)
    ok: bool


def install_routes(
    app: FastAPI,
    *,
    root: Path,
    repo: Any,
    session: Callable[..., Any],
    catalog: Callable[..., dict[str, Any]],
    results_reader: Callable[..., dict[str, Any]],
    proposal_reader: Callable[..., dict[str, Any]] | None = None,
) -> None:
    prefix = "/api/media/assistant"
    actor_dependency = Depends(session)

    def export(
        actor: dict[str, Any], context: Context, preview: DraftPreview | None = None
    ):
        try:
            # One scoped metadata transaction reuses a connection across all readers.
            # It ends before model forwarding or streaming begins.
            snapshot = getattr(repo, "db", nullcontext)
            pipeline = next(
                (s.removeprefix("media-") for s in context.subject_ids
                 if s in {"media-fast", "media-predict", "media-trends"}), None
            )
            with snapshot():
                value = export_context(
                    root,
                    repo,
                    actor,
                    context,
                    lambda: catalog(actor=actor, pipeline=pipeline) if pipeline else catalog(actor=actor),
                    results_reader,
                    proposal_reader,
                )
            if preview is not None:
                if (
                    len(json.dumps(preview.model_dump(), allow_nan=False).encode())
                    > 64000
                ):
                    raise HTTPException(
                        413, "The UI draft preview exceeds the supported size"
                    )
                safe = sanitized(preview.model_dump())
                draft = {
                    "title": safe["title"],
                    "draft_flow": [
                        f"{n.get('id', '')}: {n.get('title', '')} ({n.get('type', '')})"
                        + (" [disabled]" if n.get("off") else "")
                        for n in safe["nodes"]
                    ],
                    "connections": [
                        f"{e.get('from', '')} -> {e.get('to', '')}"
                        for e in safe["edges"]
                    ],
                    "selected_step": next(
                        (n for n in safe["nodes"] if n.get("id") == context.step_id),
                        None,
                    ),
                    "values": safe["values"],
                    "node_count": len(safe["nodes"]),
                    "coverage": "UI draft structure and selected-step settings. Other step settings are not included; this is not proof of saved or executed behavior.",
                }
                item = source(
                    value.scope,
                    "client:current-draft",
                    "Current UI draft (unverified preview)",
                    draft,
                    "client_draft",
                )
                item.uri = ""
                item.metadata = {
                    "authority": "User-supplied UI preview; unsaved and unverified. It does not establish saved workflow state, execution results, approvals, or connected capabilities."
                }
                value.sources.append(item)
            # Every citation carries enough context for a fresh authorization check.
            for item in value.sources + value.live_sources:
                if not item.uri:
                    continue
                params = {
                    "version": item.version,
                    "business_area_id": item.scope.business_area_id
                    if item.scope.tenant_id == "_product"
                    else context.business_area_id
                }
                if pipeline and item.scope.business_area_id == "media":
                    params["pipeline"] = pipeline
                if item.live:
                    params["screen"] = context.screen
                    for key in [
                        "spec_id",
                        "run_id",
                        "dataset_id",
                        "channel_id",
                        "title_id",
                        "territory",
                    ]:
                        current = getattr(context, key)
                        if current:
                            params[key] = current
                item.uri = item.uri + "?" + urlencode(params)
            return value
        except PermissionError as exc:
            raise HTTPException(
                404, "Resource does not belong to the authorized business context"
            ) from exc
        except (ValueError, KeyError) as exc:
            raise HTTPException(
                409, "The backend knowledge contract is not ready for this context"
            ) from exc

    async def forward(path: str, payload: dict[str, Any], stream: bool = False) -> Any:
        import httpx

        config = Settings.load(root)
        if len(config.secret) < 32:
            raise HTTPException(503, "Assistant gateway signing key is not configured")
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
        headers = {
            "X-Assistant-Delegation": sign(config.secret, body, audience=path),
            "Content-Type": "application/json",
        }
        if stream:

            def stream_error(status: int) -> bytes:
                unavailable = 500 <= status < 600
                payload = {
                    "code": "service_unavailable" if unavailable else "request_failed",
                    "status": status,
                    "message": (
                        "Assistant backend is unavailable."
                        if unavailable
                        else "Assistant backend could not process this request."
                    ),
                }
                return ("event: error\ndata: " + json.dumps(payload) + "\n\n").encode()

            async def relay():
                try:
                    async with (
                        httpx.AsyncClient(timeout=90, trust_env=False) as client,
                        client.stream(
                            "POST",
                            config.service_url + path,
                            content=body,
                            headers=headers,
                        ) as response,
                    ):
                        if response.status_code != 200:
                            yield stream_error(response.status_code)
                            return
                        async for part in response.aiter_bytes():
                            yield part
                except httpx.HTTPError:
                    yield stream_error(503)

            return StreamingResponse(
                relay(),
                media_type="text/event-stream",
                headers={"Cache-Control": "no-store"},
            )
        try:
            async with httpx.AsyncClient(timeout=180, trust_env=False) as client:
                response = await client.post(
                    config.service_url + path, content=body, headers=headers
                )
            if response.status_code >= 400:
                raise HTTPException(
                    response.status_code,
                    "Assistant backend could not process the authorized request",
                )
            return response.json()
        except httpx.HTTPError as exc:
            raise HTTPException(503, "Assistant backend is unavailable") from exc

    @app.post(prefix + "/messages")
    async def message(body: MessageRequest, actor=actor_dependency):
        knowledge = await asyncio.to_thread(export, actor, body.context, body.preview)
        # The sanitized preview is already in the authorized evidence bundle.
        question = Question.model_validate(
            body.model_dump(exclude={"filters", "preview"})
        )
        return await forward(
            "/v1/messages",
            {
                "request": question.model_dump(mode="json"),
                "knowledge": knowledge.model_dump(mode="json"),
                "filters": body.filters.model_dump(mode="json"),
            },
            body.stream,
        )

    @app.post(prefix + "/suggestions")
    async def suggestions(context: Context, actor=actor_dependency):
        knowledge = await asyncio.to_thread(export, actor, context)
        return await forward("/v1/suggestions", knowledge.model_dump(mode="json"))

    @app.post(prefix + "/context")
    def context(body: Context, actor=actor_dependency):
        knowledge = export(actor, body)
        return {
            "scope": knowledge.scope,
            "capabilities": knowledge.capabilities,
            "context": knowledge.context,
            "sources": [
                {
                    "id": s.storage_id,
                    "title": s.title,
                    "version": s.version,
                    "live": s.live,
                }
                for s in knowledge.sources + knowledge.live_sources
            ],
        }

    @app.post(prefix + "/knowledge/refresh")
    async def refresh(context: Context, actor=actor_dependency):
        knowledge = await asyncio.to_thread(export, actor, context)
        return await forward("/v1/index", knowledge.model_dump(mode="json"))

    @app.post(prefix + "/conversations/forget")
    async def forget(body: Question, actor=actor_dependency):
        knowledge = await asyncio.to_thread(export, actor, body.context)
        return await forward(
            "/v1/forget",
            {
                "request": body.model_dump(mode="json"),
                "knowledge": knowledge.model_dump(mode="json"),
                "filters": {},
            },
        )

    @app.get(prefix + "/history")
    async def history(
        business_area_id: str = "product",
        conversation_id: str | None = Query(default=None, min_length=1, max_length=100),
        offset: int = Query(default=0, ge=0),
        actor=actor_dependency,
    ):
        if business_area_id != "product" and not any(
            area["id"] == business_area_id for area in registry(root)["business_areas"]
        ):
            raise HTTPException(404, "Business area not found")
        value = HistoryRequest(
            scope=Scope(
                tenant_id="local-demo",
                workspace_id="studio",
                business_area_id=business_area_id,
                principal_id=principal(actor["email"]),
            ),
            conversation_id=conversation_id,
            offset=offset,
        )
        result = await forward("/v1/history", value.model_dump(mode="json"))
        return JSONResponse(
            {
                **result,
                "scope": {
                    "principal_id": value.scope.principal_id,
                    "business_area_id": value.scope.business_area_id,
                },
            },
            headers={"Cache-Control": "no-store"},
        )

    @app.get(prefix + "/sources/{ident}")
    def cited_source(
        ident: str,
        business_area_id: str = "product",
        version: str | None = None,
        pipeline: Literal["fast", "predict", "trends"] | None = None,
        spec_id: str | None = None,
        run_id: str | None = None,
        dataset_id: str | None = None,
        channel_id: str | None = None,
        title_id: str | None = None,
        territory: str | None = None,
        screen: Literal[
            "setup", "design", "data", "report", "runs", "manage", "general"
        ] = "general",
        actor=actor_dependency,
    ):
        knowledge = export(
            actor,
            Context(
                business_area_id=business_area_id,
                subject_ids=[f"media-{pipeline}"] if pipeline else [],
                spec_id=spec_id,
                run_id=run_id,
                dataset_id=dataset_id,
                channel_id=channel_id,
                title_id=title_id,
                territory=territory,
                screen=screen,
            ),
        )
        found = next(
            (
                s
                for s in knowledge.sources + knowledge.live_sources
                if s.storage_id == ident
            ),
            None,
        )
        if found is None:
            raise HTTPException(404, "Authorized source not found")
        if version is not None and found.version != version:
            raise HTTPException(409, "The source changed after the answer was generated")
        return found

    @app.post(prefix + "/internal/export")
    async def internal_export(request: Request):
        raw = await request.body()
        config = Settings.load(root)
        try:
            verify(
                config.secret,
                request.headers.get("X-Assistant-Delegation", ""),
                raw,
                audience=prefix + "/internal/export",
            )
        except DelegationError as exc:
            raise HTTPException(401, "Valid indexer authorization required") from exc
        value = InternalExport.model_validate_json(raw)
        return await asyncio.to_thread(
            export, {"email": value.owner_email, "role": "author"}, value.context
        )

    async def internal_body(request: Request) -> bytes:
        raw = await request.body()
        if len(raw) > 100000:
            raise HTTPException(413, "Indexer request too large")
        try:
            verify(
                Settings.load(root).secret,
                request.headers.get("X-Assistant-Delegation", ""),
                raw,
                audience=request.url.path,
            )
        except DelegationError as exc:
            raise HTTPException(401, "Valid indexer authorization required") from exc
        return raw

    @app.post(prefix + "/internal/changes")
    async def changes(request: Request):
        from demo.assistant.outbox import pending

        await internal_body(request)
        # Database calls wait on locks: keep them off the event loop.
        return await asyncio.to_thread(pending, repo)

    @app.post(prefix + "/internal/resource")
    async def raw_resource(request: Request):
        from demo.assistant.outbox import RESOURCE_KINDS

        value = InternalResource.model_validate_json(await internal_body(request))
        if value.kind not in RESOURCE_KINDS:
            raise HTTPException(404, "Resource type is not available to the indexer")
        obj = await asyncio.to_thread(repo.get, value.kind, value.resource_id)
        if not obj or obj["owner"] != value.owner_email:
            raise HTTPException(404, "Resource not found")
        record = resource_record(obj)
        if digest(record) != value.content_hash:
            raise HTTPException(409, "Resource changed; refresh its export")
        scope = Scope(
            tenant_id="local-demo",
            workspace_id="studio",
            business_area_id="media",
            principal_id=principal(value.owner_email),
        )
        return {"scope": scope, "record": record, "content_hash": value.content_hash}

    @app.post(prefix + "/internal/acknowledge")
    async def acknowledged(request: Request):
        from demo.assistant.outbox import acknowledge

        body = Acknowledge.model_validate_json(await internal_body(request))
        required = {"owner", "kind", "resource_id", "content_hash"}
        if any(not required <= set(item) for item in body.entries):
            raise HTTPException(422, "Incomplete indexing acknowledgement")
        await asyncio.to_thread(acknowledge, repo, body.entries, body.ok)
        return {"ok": True}
