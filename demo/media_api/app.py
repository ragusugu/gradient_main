"""Local Media API: persisted specs, isolated workers, evidence and digest-bound approvals."""
# ruff: noqa: B008 -- FastAPI dependency markers intentionally use default calls.

import hashlib
import json
import math
import os
import re
import secrets
import subprocess
import sys
import time
from contextlib import asynccontextmanager
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Literal

import yaml
from fastapi import Cookie, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from demo.media_api.datasets import (
    ROOT,
    code_fingerprint,
    fingerprint,
    register,
)
from demo.media_api import fast_routes
from demo.media_api.repository import Repository
from usecase.run import UseCase, load_block


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StudioLogin(Body):
    email: str = Field(min_length=3, max_length=200)


class Dataset(Body):
    path: str = "data/out"


class MediaDefinition(Body):
    goal: str = Field(default="", max_length=4000)
    decision: str = Field(default="", max_length=1000)
    cadence: Literal["On demand"] = "On demand"
    approver: str = Field(default="Programming head", max_length=200)
    noResponse: Literal["Hold for approval; expire after 24 hours"] = (
        "Hold for approval; expire after 24 hours"
    )
    target: Literal["Local outbox only · approval required"] = (
        "Local outbox only · approval required"
    )
    guardrails: list[str] = Field(default_factory=list, max_length=20)
    subjects: list[
        Literal[
            "media-archive",
            "media-fast",
            "media-predict",
            "media-trends",
        ]
    ] = Field(default_factory=list, max_length=5)
    kpis: list[
        Literal[
            "Rights clearance",
            "Trend uplift",
            "Slot hours",
            "Revenue",
            "Cost",
            "Margin",
        ]
    ] = Field(default_factory=list, max_length=6)


class SpecWrite(Body):
    setup: MediaDefinition | None = None
    title: str = Field(min_length=1, max_length=160)
    expected_revision: int | None = None
    workflow: dict[str, Any] | None = None
    layout: dict[str, Any] = {}
    client_key: str | None = Field(default=None, max_length=100)


class StartRun(Body):
    revision: int
    dataset_id: str
    request_key: str = Field(min_length=8, max_length=100)


PIPELINES = {"fast": "usecase/usecase.yaml", "predict": "usecase/predict.yaml", "trends": "usecase/trends.yaml"}
STARTERS = {"fast": ("fast_filter_themes",), "predict": ("predict_find_events",)}  # the block that makes the run folder
PIPELINE_OF_NAME = {"fast_channels": "fast", "fast_predict": "predict", "fast_trends": "trends"}


def canonical(pipeline: str = "fast"):
    return yaml.safe_load((ROOT / PIPELINES[pipeline]).read_text(encoding="utf-8"))


def pipeline_of(workflow) -> str:
    """Which pipeline a workflow is: by the name of its use case (the FAST channels, or the predict pipeline)."""
    return PIPELINE_OF_NAME.get((workflow or {}).get("name", ""), "fast")


def check_shapes(values):
    """Shape checks a type cannot do: tier maps keep their keys, mixes add up to 1, fill rates are shares."""
    for name in ("peak_mix", "offpeak_mix", "tier_prices"):
        if name in values and set(values[name]) != {"gold", "silver", "bronze"}:
            raise ValueError(f"{name} needs exactly gold, silver and bronze")
    for name in ("peak_mix", "offpeak_mix"):
        if name in values and abs(sum(values[name].values()) - 1) > 0.01:
            raise ValueError(f"{name} must add up to 1")
    if "fill_rate" in values and not all(0 <= x <= 1 for x in values["fill_rate"].values()):
        raise ValueError("fill_rate values are shares between 0 and 1")


def compile_workflow(value):
    """The FAST pipeline with the settings the draft carries. Steps, blocks and their order are fixed; a setting may change when
    the block's settings model accepts it (type and bounds) and the shapes that need more than a type (mixes add up to 1) hold."""
    baseline = canonical(pipeline_of(value))
    spec = UseCase.model_validate(value)
    if [s.id for s in spec.steps] != [s["id"] for s in baseline["steps"]]:
        raise ValueError("Required FAST stages/order cannot be removed or bypassed")
    steps = []
    for stage, expected in zip(spec.steps, baseline["steps"], strict=True):
        if (
            stage.block != expected.get("block")
            or stage.type != expected.get("type", "block")
            or stage.inputs != expected.get("inputs", {})
        ):
            raise ValueError(f"{stage.id}: protected block or dependencies changed")
        if stage.block:
            block = load_block(ROOT / "blocks", stage.block)
            block.block.settings_model.model_validate(stage.settings)
            check_shapes(stage.settings)
        steps.append({**expected, "settings": dict(stage.settings)} if stage.settings else dict(expected))
    if spec.blocks_dir != "blocks":
        raise ValueError("The installed block directory is required")
    baseline["steps"] = steps
    baseline["description"] = value.get("description", baseline.get("description", ""))
    return baseline


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def create_app(state_dir: Path | None = None, launch_workers=True):
    state_dir = (state_dir or ROOT / "runs/media-studio").resolve()
    repo = Repository(state_dir)

    @asynccontextmanager
    async def lifespan(_app):
        try:
            yield
        finally:
            repo.close()

    app = FastAPI(title="ROIzor Media Studio", version="1.0.0", lifespan=lifespan)
    app.state.repo = repo
    @app.middleware("http")
    async def local_origin(request: Request, call_next):
        origin = request.headers.get("origin")
        if origin and origin not in {
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:8000",
            "http://127.0.0.1:8000",
        }:
            from fastapi.responses import JSONResponse

            return JSONResponse({"detail": "Untrusted browser origin"}, status_code=403)
        return await call_next(request)

    def session(media_session: str | None = Cookie(default=None)):
        token = hashlib.sha256((media_session or "").encode()).hexdigest()
        found = repo.get("session", token)
        if found is None or found["body"]["expires"] < time.time():
            raise HTTPException(401, "Connect with a local Media access code")
        return found["body"]

    def owned(kind, ident, actor):
        obj = repo.get(kind, ident)
        if obj is None or (
            obj["owner"] != actor["email"] and actor["role"] != "programming_head"
        ):
            raise HTTPException(404, "Item not found")
        return obj

    def public(obj):
        result = {**obj, "body": dict(obj["body"])}
        for name in ("path", "folder", "pid"):
            result["body"].pop(name, None)
        return result

    def reconcile(ident):
        with repo.db() as db:
            db.execute("BEGIN IMMEDIATE")
            job = repo.get("job", ident, db)
            if not job or job["state"] not in ("queued", "running", "cancel_requested"):
                return job
            last = job["body"].get("heartbeat", job["updated"])
            deadline = 120 if job["state"] == "queued" else 30
            if time.time() - last > deadline:
                job["body"]["error"] = (
                    "Worker interrupted; start a new explicit run against this snapshot"
                )
                return repo.put(
                    "job", ident, job["owner"], "interrupted", job["body"], db=db
                )
            return job

    def checked_layout(layout):
        allowed = {s["id"] for p in PIPELINES for s in canonical(p)["steps"]}
        for ident, position in layout.items():
            if (
                ident not in allowed
                or not isinstance(position, dict)
                or set(position) != {"x", "y"}
            ):
                raise HTTPException(
                    422, "Layout must identify existing Media steps with x/y positions"
                )
            if any(
                isinstance(n, bool)
                or not isinstance(n, (int, float))
                or not math.isfinite(n)
                or abs(n) > 100000
                for n in position.values()
            ):
                raise HTTPException(
                    422,
                    "Layout coordinates must be finite numbers within the canvas bounds",
                )
        return layout

    @app.get("/api/media/health")
    def health():
        return {
            "ok": True,
            "mode": "local-demo",
            "model": "configured-adapter"
            if os.environ.get("MEDIA_ENABLE_MODEL") == "1"
            else "offline-safe-fallback",
            "schema_version": 1,
            "database_backend": repo.backend,
        }

    def issue_session(email, role, response, identity_mode):
        token = secrets.token_urlsafe(32)
        actor = {
            "email": email.strip().lower(),
            "role": role,
            "expires": time.time() + 8 * 3600,
            "identity_mode": identity_mode,
        }
        repo.put(
            "session",
            hashlib.sha256(token.encode()).hexdigest(),
            actor["email"],
            "active",
            actor,
        )
        response.set_cookie(
            "media_session",
            token,
            httponly=True,
            samesite="strict",
            max_age=8 * 3600,
            path="/api/media",
        )
        return actor

    @app.post("/api/media/session")
    def studio_login(body: StudioLogin, request: Request, response: Response):
        # The starter's email-only sign-in is a local demo identity, not SSO.
        # Roles come from operator configuration, never a role supplied by UI.
        if (
            os.environ.get("MEDIA_ALLOW_LOCAL_STUDIO_SESSION", "1") != "1"
            or not request.client
            or request.client.host not in {"127.0.0.1", "::1"}
            or request.headers.get("origin")
            not in {
                "http://127.0.0.1:5173",
                "http://localhost:5173",
                "http://127.0.0.1:8000",
                "http://localhost:8000",
            }
        ):
            raise HTTPException(403, "Studio demo sign-in is available locally only")
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", body.email.strip()):
            raise HTTPException(422, "Valid email required")
        heads = {
            email.strip().lower()
            for email in os.environ.get("MEDIA_PROGRAMMING_HEAD_EMAILS", "").split(",")
            if email.strip()
        }
        role = "programming_head" if body.email.strip().lower() in heads else "author"
        return issue_session(body.email, role, response, "local-studio-demo")

    @app.get("/api/media/session")
    def whoami(actor=Depends(session)):
        return actor

    @app.delete("/api/media/session")
    def logout(response: Response, media_session: str | None = Cookie(default=None)):
        with repo.db() as db:
            db.execute(
                "DELETE FROM objects WHERE kind=? AND id=?",
                ("session", hashlib.sha256((media_session or "").encode()).hexdigest()),
            )
        response.delete_cookie("media_session", path="/api/media")
        return {"ok": True}

    @app.get("/api/media/catalog")
    def catalog(pipeline: str = Query("fast", pattern="^(fast|predict|trends)$"), actor=Depends(session)):
        flow = canonical(pipeline)
        blocks = []
        for stage in flow["steps"]:
            if not stage.get("block"):
                blocks.append(
                    {
                        "step_id": stage["id"],
                        "approval": True,
                        "description": stage.get(
                            "message", "Programming-head approval"
                        ),
                    }
                )
                continue
            loaded = load_block(ROOT / "blocks", stage["block"])
            blocks.append(
                {
                    "step_id": stage["id"],
                    "manifest": loaded.manifest.model_dump(),
                    "settings_schema": loaded.block.settings_model.model_json_schema(),
                    "input_schema": loaded.block.input_model.model_json_schema(),
                    "output_schema": loaded.block.output_model.model_json_schema(),
                    "settings": stage.get("settings", {}),
                }
            )
        return {
            "business_area": "Media and Entertainment",
            "decision_type": "decision",
            "schema_version": 1,
            "workflow": flow,
            "blocks": blocks,
            "currency": "USD",
            "subjects": [
                "Archive catalogue",
                "Rights and contracts",
                "Audience demand",
                "Ad economics",
                "FAST channel launch",
            ],
        }

    @app.get("/api/media/setup")
    def setup(dataset_id: str = "", pipeline: str = Query("fast", pattern="^(fast|predict|trends)$"), actor=Depends(session)):
        """What the FAST pipeline reads and is set by, from the real manifests: every block with every setting."""
        dataset = None
        if dataset_id:
            found = owned("dataset", dataset_id, actor)
            folder = Path(found["body"]["path"])
            try:
                stale = fingerprint(ROOT / found["body"]["source"]) != found["body"]["fingerprint"]
            except (OSError, ValueError):
                stale = True
            meta = found["body"]["meta"]
            params = meta.get("params") or {}
            start = date.fromisoformat(meta["as_of_date"]) + timedelta(days=int(params.get("launch_offset_days", 7)))
            dataset = {
                "id": found["id"],
                "source": found["body"]["source"],
                "asOf": meta["as_of_date"],
                "launchWeek": [start.isoformat(), (start + timedelta(days=int(params.get("launch_days", 7)) - 1)).isoformat()],
                "fingerprint": found["body"]["fingerprint"][:12],
                "stale": stale,
                "inventory": found["body"]["inventory"],
                "files": sorted(p.name for p in folder.glob("*.csv")),
            }
        provider = os.environ.get("MODEL_PROVIDER", "").strip().lower()
        return {
            "workflow": fast_routes.workflow(pipeline),
            "dataset": dataset,
            "model": {
                "enabled": os.environ.get("MEDIA_ENABLE_MODEL") == "1",
                "provider": provider or "offline",
                "id": os.environ.get("MODEL_ID", "") if provider else "",
                "budgetUsd": os.environ.get("MODEL_BUDGET_USD", ""),
                "role": "the agent filters themes, plans each day of the week and plans the ads; code checks every answer and a rule-based builder takes over when the agent cannot",
            },
        }

    @app.post("/api/media/datasets")
    def add_dataset(body: Dataset, actor=Depends(session)):
        try:
            data = register(body.path, state_dir)
        except (ValueError, OSError, KeyError) as exc:
            raise HTTPException(422, str(exc)) from exc
        ident = digest([actor["email"], data["fingerprint"]])[:24]
        return public(repo.put("dataset", ident, actor["email"], "registered", data))

    @app.get("/api/media/datasets")
    def datasets(actor=Depends(session)):
        return [public(x) for x in repo.list("dataset", actor["email"])]

    @app.post("/api/media/specs")
    def create_spec(body: SpecWrite, actor=Depends(session)):
        try:
            workflow = compile_workflow(body.workflow or canonical())
        except (ValueError, TypeError) as exc:
            raise HTTPException(422, str(exc)) from exc
        if not body.title.strip():
            raise HTTPException(422, "Use case name cannot be blank")
        ident = (
            digest([actor["email"], body.client_key])[:24]
            if body.client_key
            else secrets.token_hex(12)
        )
        with repo.db() as db:
            db.execute("BEGIN IMMEDIATE")
            return repo.get("spec", ident, db) or repo.put(
                "spec",
                ident,
                actor["email"],
                "draft",
                {
                    "title": body.title.strip(),
                    "setup": body.setup.model_dump() if body.setup else {},
                    "workflow": workflow,
                    "layout": checked_layout(body.layout),
                },
                db=db,
            )

    @app.get("/api/media/specs")
    def specs(actor=Depends(session)):
        return repo.list("spec", actor["email"])

    @app.get("/api/media/specs/{ident}")
    def get_spec(ident: str, actor=Depends(session)):
        return public(owned("spec", ident, actor))

    @app.put("/api/media/specs/{ident}")
    def save_spec(ident: str, body: SpecWrite, actor=Depends(session)):
        original = owned("spec", ident, actor)
        if original["owner"] != actor["email"]:
            raise HTTPException(403, "Only the author can edit this draft")
        try:
            workflow = compile_workflow(body.workflow or canonical())
        except (ValueError, TypeError) as exc:
            raise HTTPException(422, str(exc)) from exc
        layout = checked_layout(body.layout)
        if not body.title.strip():
            raise HTTPException(422, "Use case name cannot be blank")
        with repo.db() as db:
            db.execute("BEGIN IMMEDIATE")
            current = repo.get("spec", ident, db)
            if body.expected_revision != current["revision"]:
                raise HTTPException(
                    409, "Draft changed in another tab; reload before saving"
                )
            return repo.put(
                "spec",
                ident,
                current["owner"],
                "draft",
                {
                    "title": body.title.strip(),
                    "workflow": workflow,
                    "layout": layout,
                    "setup": body.setup.model_dump()
                    if body.setup
                    else current["body"].get("setup", {}),
                },
                current["revision"] + 1,
                db,
            )

    @app.post("/api/media/specs/{ident}/validate")
    def validate(ident: str, actor=Depends(session)):
        current = owned("spec", ident, actor)
        compile_workflow(current["body"]["workflow"])
        return {
            "valid": True,
            "revision": current["revision"],
            "steps": len(current["body"]["workflow"]["steps"]),
        }

    def runnable_workflow(saved):
        """A draft saved under an older edition of the template (a step added, a setting changed) runs on today's."""
        try:
            return compile_workflow(saved)
        except ValueError:
            ids = [s["id"] for s in saved.get("steps", [])]
            which = pipeline_of(saved)
            if set(ids) <= {s["id"] for s in canonical(which)["steps"]}:
                return compile_workflow(canonical(which))
            raise

    def with_run(workflow, dataset, job_id):
        """The step that starts the run's folder gets its own folder (runs/fast/<job id> or runs/predict/<job id>); a FAST run also gets the registered snapshot."""
        which = pipeline_of(workflow)
        first = next((s for s in workflow["steps"] if s.get("block") in STARTERS.get(which, ())), None)
        if first is None:
            return workflow  # the Trends pipeline writes trends.csv into data/out and needs no run folder
        if which == "predict":
            first["settings"] = {**first.get("settings", {}), "run_dir": f"runs/predict/{job_id}"}
        else:
            first["settings"] = {
                **first.get("settings", {}),
                "dataset_dir": str(Path(dataset["body"]["path"]).relative_to(ROOT)),
                "run_dir": f"runs/fast/{job_id}",
            }
        return workflow

    @app.post("/api/media/specs/{ident}/runs", status_code=202)
    def start_run(ident: str, body: StartRun, actor=Depends(session)):
        spec = owned("spec", ident, actor)
        if spec["owner"] != actor["email"]:
            raise HTTPException(403, "Only the author can run this draft")
        dataset = owned("dataset", body.dataset_id, actor)
        if spec["revision"] != body.revision:
            raise HTTPException(409, "Run requires the current saved revision")
        job_id = digest([actor["email"], ident, body.request_key])[:24]
        for previous in repo.list("job"):
            reconcile(previous["id"])
        with repo.db() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = repo.get("job", job_id, db)
            if existing:
                if (
                    existing["body"]["revision"] != body.revision
                    or existing["body"]["dataset_id"] != body.dataset_id
                ):
                    raise HTTPException(
                        409, "Request key was used with different inputs"
                    )
                return public(existing)
            active = db.execute(
                "SELECT count(*) FROM objects WHERE kind='job' AND state IN ('queued','running','cancel_requested')"
            ).fetchone()[0]
            if active:
                raise HTTPException(
                    409, "A local worker is busy; wait for or cancel that run"
                )
            data = {
                "spec_id": ident,
                "revision": body.revision,
                "dataset_id": dataset["id"],
                "dataset_as_of": dataset["body"]["meta"]["as_of_date"],
                "workflow": with_run(runnable_workflow(spec["body"]["workflow"]), dataset, job_id),
                "workspace": job_id,
                "pipeline": pipeline_of(spec["body"]["workflow"]),
                "code_fingerprint": code_fingerprint(),
                "request_key": body.request_key,
            }
            job = repo.put("job", job_id, actor["email"], "queued", data, db=db)
        if launch_workers:
            folder = state_dir / "jobs" / job_id
            folder.mkdir(parents=True, exist_ok=True)
            with (folder / "worker.log").open("ab") as output:
                try:
                    subprocess.Popen(
                        [
                            sys.executable,
                            "-m",
                            "demo.media_api.worker",
                            str(state_dir),
                            job_id,
                        ],
                        cwd=ROOT,
                        stdin=subprocess.DEVNULL,
                        stdout=output,
                        stderr=output,
                        creationflags=subprocess.CREATE_NO_WINDOW
                        if os.name == "nt"
                        else 0,
                    )
                except OSError as exc:
                    data["error"] = str(exc)
                    repo.put("job", job_id, actor["email"], "failed", data)
                    raise HTTPException(500, "Worker could not start") from exc
        return public(job)

    @app.get("/api/media/runs")
    def runs(actor=Depends(session)):
        return [public(reconcile(x["id"])) for x in repo.list("job", actor["email"])]

    @app.get("/api/media/runs/{ident}")
    def run(ident: str, actor=Depends(session)):
        owned("job", ident, actor)
        return public(reconcile(ident))

    @app.get("/api/media/runs/{ident}/events")
    def events(ident: str, after: int = Query(default=0, ge=0), actor=Depends(session)):
        owned("job", ident, actor)
        return repo.events(ident, after)

    @app.post("/api/media/runs/{ident}/cancel")
    def cancel(ident: str, actor=Depends(session)):
        with repo.db() as db:
            db.execute("BEGIN IMMEDIATE")
            job = owned("job", ident, actor)
            if job["state"] in ("queued", "running"):
                target = "cancelled" if job["state"] == "queued" else "cancel_requested"
                return public(
                    repo.put("job", ident, job["owner"], target, job["body"], db=db)
                )
            return public(job)

    @app.get("/api/media/runs/{ident}/steps/{step}/output")
    def step_output(ident: str, step: str, actor=Depends(session)):
        job = owned("job", ident, actor)
        allowed = {s["id"] for s in job["body"]["workflow"]["steps"]}
        if step not in allowed:
            raise HTTPException(404, "Step not found")
        path = state_dir / "jobs" / ident / "outputs.json"
        if not path.is_file():
            raise HTTPException(404, "Step output is not available yet")
        values = json.loads(path.read_text(encoding="utf-8"))
        if step not in values:
            raise HTTPException(404, "Step has no saved output")

        def preview(value, depth=0):
            if depth > 5:
                return {"summary": "Expand the saved run artifact for deeper values"}
            if isinstance(value, list):
                return {
                    "total": len(value),
                    "items": [preview(v, depth + 1) for v in value[:20]],
                    "truncated": len(value) > 20,
                }
            if isinstance(value, dict):
                return {k: preview(v, depth + 1) for k, v in list(value.items())[:40]}
            return value

        return {"step": step, "run_id": ident, "output": preview(values[step])}

    @app.get("/api/media/runs/{ident}/artifacts/{name}")
    def artifact(ident: str, name: str, actor=Depends(session)):
        owned("job", ident, actor)
        if (
            name not in {"results.json", "record.json", "pipeline.yaml"}
            or not (state_dir / "jobs" / ident / name).is_file()
        ):
            raise HTTPException(404, "Artifact not found")
        return FileResponse(state_dir / "jobs" / ident / name, filename=name)

    fast_routes.register(app, session)

    from demo.assistant.gateway import install_routes

    def job_results(job):
        raw = (state_dir / "jobs" / job["id"] / "results.json").read_bytes()
        if hashlib.sha256(raw).hexdigest() != job["body"].get("results_sha256"):
            raise HTTPException(409, "Run artifacts changed; run again")
        return json.loads(raw)

    install_routes(
        app, root=ROOT, repo=repo, session=session,
        catalog=lambda actor, pipeline="fast": catalog(pipeline=pipeline, actor=actor),
        results_reader=job_results,
    )
    return app


app = create_app()
