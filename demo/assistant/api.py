"""Independent assistant HTTP process, accepting only signed product exports."""

from __future__ import annotations

import asyncio
import json
import threading
from contextlib import asynccontextmanager, suppress
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import Field, ValidationError

from demo.assistant.models import Contract, Export, Filter, HistoryRequest, Question
from demo.assistant.security import DelegationError, verify
from demo.assistant.service import AssistantService
from demo.assistant.settings import Settings


class Envelope(Contract):
    request: Question
    knowledge: Export
    filters: Filter = Field(default_factory=Filter)


def create_app(
    service: AssistantService | None = None, settings: Settings | None = None
) -> FastAPI:
    config = settings or Settings.load()

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        # Initialize clients and verify the vector schema before the first chat.
        # No embedding or chat model request is sent during this warmup.
        if service is None and not config.missing():
            with suppress(HTTPException):
                await asyncio.to_thread(backend)
        try:
            yield
        finally:
            engine = application.state.service
            if engine is not None and hasattr(engine.store, "close"):
                await asyncio.to_thread(engine.store.close)

    app = FastAPI(
        title="ROIzor Product and Business Assistant",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.state.service = service
    app.state.initialization_error = None

    def backend() -> AssistantService:
        if app.state.service is None:
            try:
                app.state.service = config.build()
                app.state.initialization_error = None
            except Exception as exc:
                app.state.initialization_error = type(exc).__name__
                raise HTTPException(
                    503,
                    "Assistant infrastructure is not ready; check backend configuration and the vector extension",
                ) from exc
        return app.state.service

    async def authorized(request: Request) -> bytes:
        payload = bytearray()
        async for part in request.stream():
            payload.extend(part)
            if len(payload) > 8_000_000:
                raise HTTPException(
                    413, "Knowledge export exceeds the supported request size"
                )
        try:
            verify(
                config.secret,
                request.headers.get("X-Assistant-Delegation", ""),
                bytes(payload),
                audience=request.url.path,
            )
        except DelegationError as exc:
            raise HTTPException(
                401, "Valid product-gateway authorization is required"
            ) from exc
        return bytes(payload)

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {
            "ok": True,
            "configured": not config.missing(),
            "ready": app.state.service is not None,
            "missing_configuration": config.missing(),
            "initialization_error": app.state.initialization_error,
            "language": "en",
            "read_only": True,
            "chat_backend": config.values.get("ASSISTANT_CHAT_BACKEND", "foundry-gpt"),
            "chat_deployment": config.values.get(
                "ASSISTANT_CHAT_DEPLOYMENT", "gradient-gpt-6-1-sol"
            ),
        }

    @app.post("/v1/messages")
    async def messages(request: Request) -> Any:
        try:
            value = Envelope.model_validate_json(await authorized(request))
        except ValidationError as exc:
            raise HTTPException(
                422, "Unsupported or invalid assistant request contract"
            ) from exc
        engine = backend()
        if not value.request.stream:
            try:
                return await asyncio.to_thread(
                    engine.answer, value.request, value.knowledge, value.filters
                )
            except PermissionError as exc:
                raise HTTPException(
                    404, "Authorized context or conversation not found"
                ) from exc

        async def events():
            loop = asyncio.get_running_loop()
            queue: asyncio.Queue[str] = asyncio.Queue()
            cancelled = threading.Event()

            def notify(stage: str) -> None:
                loop.call_soon_threadsafe(queue.put_nowait, stage)

            task = asyncio.create_task(
                asyncio.to_thread(
                    engine.answer,
                    value.request,
                    value.knowledge,
                    value.filters,
                    notify,
                    cancelled,
                )
            )
            try:
                while not task.done() or not queue.empty():
                    try:
                        stage = await asyncio.wait_for(queue.get(), timeout=0.2)
                        yield (
                            "event: progress\ndata: "
                            + json.dumps({"message": stage})
                            + "\n\n"
                        )
                    except TimeoutError:
                        pass
                answer = await task
                for citation in answer.citations:
                    yield (
                        "event: citation\ndata: " + citation.model_dump_json() + "\n\n"
                    )
                # Text is delivered after evidence/language validation, not as unvalidated tokens.
                yield "event: final\ndata: " + answer.model_dump_json() + "\n\n"
            except asyncio.CancelledError:
                cancelled.set()
                raise
            except PermissionError:
                yield 'event: error\ndata: {"code":"request_failed","status":404,"message":"Authorized context or conversation not found."}\n\n'
            except (ValidationError, ValueError):
                yield 'event: error\ndata: {"code":"request_failed","status":422,"message":"The assistant request is invalid."}\n\n'
            except Exception:
                yield 'event: error\ndata: {"code":"generation_failed","message":"The assistant could not complete this request."}\n\n'
            finally:
                cancelled.set()

        return StreamingResponse(
            events(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store"},
        )

    @app.post("/v1/index")
    async def index(request: Request) -> Any:
        try:
            value = Export.model_validate_json(await authorized(request))
            return await asyncio.to_thread(backend().index, value)
        except ValidationError as exc:
            raise HTTPException(422, "Unsupported knowledge export contract") from exc
        except PermissionError as exc:
            raise HTTPException(
                403, "Knowledge source is outside its authorized scope"
            ) from exc

    @app.post("/v1/suggestions")
    async def suggestions(request: Request) -> Any:
        from demo.assistant.retrieval import suggestion_text

        value = Export.model_validate_json(await authorized(request))
        if value.context.business_area_id != value.scope.business_area_id:
            raise HTTPException(
                403, "Context does not match the authorized business area"
            )
        # Suggestions need authorized source evidence, but no model deployment.
        for source in value.sources:
            from demo.assistant.storage import allowed_source

            if not allowed_source(source, value.scope):
                raise HTTPException(
                    403, "Knowledge source is outside its authorized scope"
                )
        return {
            "questions": suggestion_text(
                value.sources,
                value.context.screen,
                value.context.step_id,
                bool(value.context.run_id),
            ),
            "scope": value.scope,
            "context_version": value.context.context_version,
        }

    @app.post("/v1/history")
    async def history(request: Request) -> Any:
        value = HistoryRequest.model_validate_json(await authorized(request))
        return await asyncio.to_thread(
            backend().store.history, value.scope, value.conversation_id, value.offset
        )

    @app.post("/v1/forget")
    async def forget(request: Request) -> Any:
        value = Envelope.model_validate_json(await authorized(request))
        backend().validate(value.knowledge)
        if not value.request.conversation_id:
            raise HTTPException(422, "Conversation identifier required")
        try:
            backend().store.forget(value.knowledge.scope, value.request.conversation_id)
        except PermissionError as exc:
            raise HTTPException(404, "Conversation not found") from exc
        return {"ok": True}

    @app.exception_handler(PermissionError)
    async def denied(request: Request, exc: PermissionError) -> JSONResponse:
        return JSONResponse(
            {"detail": "Authorized resource not found"}, status_code=404
        )

    @app.exception_handler(ValidationError)
    async def invalid_contract(request: Request, exc: ValidationError) -> JSONResponse:
        return JSONResponse(
            {"detail": "Unsupported or invalid assistant contract"}, status_code=422
        )

    @app.exception_handler(ValueError)
    async def invalid_value(request: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(
            {"detail": "The authorized assistant context is invalid"}, status_code=422
        )

    @app.exception_handler(Exception)
    async def unavailable(request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(
            {
                "detail": "Assistant backend is unavailable; consult operator diagnostics"
            },
            status_code=503,
        )

    return app


app = create_app()
