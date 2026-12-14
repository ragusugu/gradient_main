"""Generic product knowledge plus versioned, live product-side exports."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from demo.assistant.models import Context, Export, Scope, Source, digest
from demo.assistant.storage import public_scope


def principal(email: str) -> str:
    return digest(email.strip().lower())


def sanitized(value: Any) -> Any:
    if isinstance(value, dict):

        def permitted(key: str) -> bool:
            name = re.sub(r"[^a-z0-9]", "", key.lower())
            return name not in {
                "path",
                "folder",
                "pid",
                "heartbeat",
                "environment",
                "password",
                "secret",
                "token",
                "apikey",
                "accesskey",
                "authorization",
                "cookie",
                "connectionstring",
                "databaseurl",
                "credentials",
            } and not name.endswith(
                (
                    "password",
                    "secret",
                    "apikey",
                    "accesstoken",
                    "refreshtoken",
                    "privatekey",
                    "connectionstring",
                    "databaseurl",
                )
            )

        return {k: sanitized(v) for k, v in value.items() if permitted(k)}
    if isinstance(value, list):
        return [sanitized(v) for v in value]
    return value


def registry(root: Path) -> dict[str, Any]:
    value = json.loads((root / "knowledge/catalog.json").read_text(encoding="utf-8"))
    if value["schema_version"].split(".")[0] != "1":
        raise ValueError("Unsupported product registry major version")
    return value


def projection(value: Any, *, items: int = 20, depth: int = 0) -> Any:
    """Bound retrieval metadata; full sanitized records are archived separately."""
    if depth >= 8:
        return {
            "projection_omitted": True,
            "reason": "Nested content is in the full snapshot",
        }
    if isinstance(value, dict):
        pairs = list(value.items())
        result = {
            k: projection(v, items=items, depth=depth + 1) for k, v in pairs[:100]
        }
        if len(pairs) > 100:
            result["_projection"] = {"total_fields": len(pairs), "truncated": True}
        return result
    if isinstance(value, list):
        sampled = [projection(v, items=items, depth=depth + 1) for v in value[:items]]
        return (
            sampled
            if len(value) <= items
            else {"items": sampled, "total_items": len(value), "truncated": True}
        )
    if isinstance(value, str) and len(value) > 3000:
        return {
            "excerpt": value[:3000],
            "total_characters": len(value),
            "truncated": True,
        }
    return value


def resource_record(obj: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": obj["id"],
        "revision": obj["revision"],
        "state": obj["state"],
        "body": sanitized(obj["body"]),
    }


def retrieval_record(record: dict[str, Any]) -> dict[str, Any]:
    text = json.dumps(record, ensure_ascii=False, default=str)
    if len(text) <= 60000:
        return record
    result = projection(record)
    if len(json.dumps(result, ensure_ascii=False)) > 150000:
        result = projection(record, items=3)
    if len(json.dumps(result, ensure_ascii=False)) > 300000:
        result = {
            "id": record["id"],
            "revision": record["revision"],
            "state": record["state"],
            "metadata_omitted": True,
        }
    return {
        "knowledge_projection": result,
        "full_snapshot_hash": digest(record),
        "coverage": "Bounded retrieval metadata. Truncated lists are samples; exact business facts require an authorized live reader. The full sanitized record is stored separately in Blob.",
    }


def source(
    scope: Scope,
    ident: str,
    title: str,
    value: Any,
    kind: str,
    *,
    subjects: list[str] | None = None,
    resources: list[str] | None = None,
    live: bool = False,
    observed: datetime | None = None,
) -> Source:
    text = (
        value
        if isinstance(value, str)
        else json.dumps(
            value, ensure_ascii=False, sort_keys=True, indent=2, default=str
        )
    )
    item = Source(
        source_id=ident,
        title=title,
        text=text,
        kind=kind,
        version=digest(text),
        scope=scope,
        subject_ids=subjects or [],
        resource_ids=resources or [],
        live=live,
        observed_at=observed or datetime.now(UTC),
    )
    return item.model_copy(
        update={"uri": "/api/media/assistant/sources/" + item.storage_id}
    )


def export_context(
    root: Path,
    repo: Any,
    actor: dict[str, Any],
    context: Context,
    runtime_catalog: Callable[[], dict[str, Any]],
    results_reader: Callable[[dict[str, Any]], dict[str, Any]],
    proposal_reader: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
) -> Export:
    areas = registry(root)["business_areas"]
    area = next((a for a in areas if a["id"] == context.business_area_id), None)
    if area is None and context.business_area_id != "product":
        raise PermissionError("Unknown business area")
    valid_subjects = {s["id"] for s in area["subjectAreas"]} if area else set()
    if not set(context.subject_ids) <= valid_subjects:
        raise PermissionError("Subject does not belong to the selected business area")
    scope = Scope(
        tenant_id="local-demo",
        workspace_id="studio",
        business_area_id=context.business_area_id,
        principal_id=principal(actor["email"]),
        identity_mode="local-demo",
    )
    guide_path = root / "knowledge/product-guide.md"
    sources = [
        source(
            public_scope("product"),
            "product:guide",
            "Product and business guide",
            guide_path.read_text(encoding="utf-8"),
            "product_guide",
            observed=datetime.fromtimestamp(guide_path.stat().st_mtime, UTC),
        )
    ]
    sources.append(
        source(
            public_scope("product"),
            "product:capabilities",
            "Business areas and supported capabilities",
            [
                {"id": a["id"], "name": a["name"], "capability": a["capability"]}
                for a in areas
            ],
            "capabilities",
        )
    )
    # Keep public catalog names together so JSON chunk/compression boundaries cannot
    # separate a business area from its actual subject-area examples.
    sources.append(
        source(
            public_scope("product"),
            "product:subject-catalog",
            "Business area and subject area catalog",
            "\n\n".join(
                "## "
                + a["name"]
                + " business area\nSubject areas: "
                + "; ".join(subject["name"] for subject in a["subjectAreas"])
                + ". Select one subject area at a time."
                for a in areas
            ),
            "product_catalog",
        )
    )
    inventory = json.loads(
        (root / "knowledge/sources.json").read_text(encoding="utf-8")
    )
    if inventory["schema_version"].split(".")[0] != "1":
        raise ValueError("Unsupported document inventory contract")
    for document in inventory["documents"]:
        if document["area"] not in {"product", context.business_area_id}:
            continue
        path = (root / document["path"]).resolve()
        if not path.is_relative_to(root.resolve()) or path.suffix.lower() not in {
            ".md",
            ".txt",
        }:
            raise ValueError("Document is outside the reviewed source inventory")
        if not path.is_file():
            raise ValueError("A required knowledge document is unavailable")
        item = source(
            public_scope(document["area"]),
            document["id"],
            document["title"],
            path.read_text(encoding="utf-8"),
            document["kind"],
            observed=datetime.fromtimestamp(path.stat().st_mtime, UTC),
        )
        item.metadata = {"authority": document["authority"]}
        sources.append(item)
    live_sources: list[Source] = []
    if area:
        sources.append(
            source(
                public_scope(area["id"]),
                "area:" + area["id"],
                area["name"] + " definitions",
                area,
                "business_definitions",
            )
        )
    selected = {
        "spec": context.spec_id,
        "job": context.run_id,
        "dataset": context.dataset_id,
    }
    if any(selected.values()) and context.business_area_id != "media":
        raise PermissionError("Selected resources do not belong to this business area")
    for kind, ident in selected.items():
        if ident:
            item = repo.get(kind, ident)
            # Current demo roles do not constitute a cross-workspace sharing grant.
            if item is None or item["owner"] != actor["email"]:
                raise PermissionError("Resource not found")
    if context.business_area_id == "media":
        catalog = runtime_catalog()
        stages = catalog["workflow"]["steps"]
        known_steps = {s["id"] for s in stages}
        if context.step_id and context.step_id not in known_steps:
            raise PermissionError("Selected step is not in the published workflow")
        sources.append(
            source(
                public_scope("media"),
                "media:workflow",
                "Published Media workflow and dependencies",
                catalog["workflow"],
                "workflow_definition",
            )
        )
        for block in catalog["blocks"]:
            block_name = block.get("manifest", {}).get("name", block["step_id"])
            subjects = [
                s["id"]
                for s in area["subjectAreas"]
                if any(b["id"] == block_name for b in s["blocks"])
            ]
            sources.append(
                source(
                    public_scope("media"),
                    "block:" + block["step_id"],
                    "Block contract: " + block_name,
                    block,
                    "block_contract",
                    subjects=subjects,
                    resources=[block["step_id"], block_name],
                )
            )
        # Read current actor-owned resources. Unknown fields remain data, not interface code.
        for kind in ["dataset", "spec", "job", "proposal", "emission"]:
            values = repo.list(kind, actor["email"])
            for obj in values:
                body = sanitized(obj["body"])
                stable = resource_record(obj)
                projected = retrieval_record(stable)
                item = source(
                    scope,
                    kind + ":" + obj["id"],
                    (kind.title() + ": " + str(body.get("title", obj["id"])))[:300],
                    projected,
                    kind,
                    resources=[obj["id"]],
                    observed=datetime.fromtimestamp(obj["updated"], UTC),
                )
                if projected is not stable:
                    item.metadata = {
                        "raw_snapshot": {
                            "kind": kind,
                            "resource_id": obj["id"],
                            "content_hash": digest(stable),
                        },
                        "authority": "Bounded metadata projection of an authorized record; not a complete row dataset.",
                    }
                sources.append(item)
        if context.dataset_id:
            dataset = repo.get("dataset", context.dataset_id)
            live_sources.append(
                source(
                    scope,
                    "live:dataset:" + dataset["id"],
                    "Current registered dataset metadata",
                    {
                        "id": dataset["id"],
                        "state": dataset["state"],
                        "registered_record": retrieval_record(resource_record(dataset)),
                        "freshness": "Current registered metadata; this reader does not independently rescan source files.",
                    },
                    "live_dataset",
                    live=True,
                    resources=[dataset["id"]],
                )
            )
        if context.spec_id:
            spec = repo.get("spec", context.spec_id)
            live_sources.append(
                source(
                    scope,
                    "live:spec:" + spec["id"],
                    "Current saved workflow",
                    {
                        "id": spec["id"],
                        "revision": spec["revision"],
                        "state": spec["state"],
                        "setup": sanitized(spec["body"].get("setup")),
                        "workflow": sanitized(spec["body"].get("workflow")),
                    },
                    "live_spec",
                    live=True,
                    resources=[spec["id"]],
                )
            )
        if context.run_id:
            job = repo.get("job", context.run_id)
            if context.spec_id and job["body"].get("spec_id") != context.spec_id:
                raise PermissionError("Run does not belong to the selected workflow")
            if (
                context.dataset_id
                and job["body"].get("dataset_id") != context.dataset_id
            ):
                raise PermissionError("Run does not belong to the selected dataset")
            state = sanitized(job["body"])
            state.update({"run_id": job["id"], "state": job["state"]})
            live_sources.append(
                source(
                    scope,
                    "live:run:" + job["id"],
                    "Current selected run state",
                    state,
                    "live_run",
                    live=True,
                    resources=[job["id"]],
                )
            )
            if job["state"] == "complete":
                results = results_reader(job)
                records = results.get("records", {})
                facts: dict[str, Any] = {
                    "run_id": job["id"],
                    "counts": {
                        k: len(v) for k, v in records.items() if isinstance(v, list)
                    },
                }
                for kind, rows in records.items():
                    if not isinstance(rows, list):
                        continue
                    selected_rows = rows
                    for field, value in [
                        ("channel_id", context.channel_id),
                        ("title_id", context.title_id),
                        ("territory", context.territory),
                    ]:
                        if value:
                            selected_rows = [
                                r for r in selected_rows if r.get(field) == value
                            ]
                    facts[kind] = {
                        "total": len(selected_rows),
                        "items": selected_rows[:30],
                        "truncated": len(selected_rows) > 30,
                    }
                live_sources.append(
                    source(
                        scope,
                        "live:results:" + job["id"],
                        "Selected run report facts and evidence",
                        facts,
                        "live_report",
                        live=True,
                        resources=[job["id"]],
                    )
                )
    if context.business_area_id == "media" and context.screen == "manage":
        proposals = repo.list("proposal", actor["email"])
        if context.spec_id:
            proposals = [
                p for p in proposals if p["body"].get("spec_id") == context.spec_id
            ]
        if context.run_id:
            proposals = [
                p for p in proposals if p["body"].get("run_id") == context.run_id
            ]
        entries = []
        for proposal in proposals:
            valid = None
            reason = "Snapshot validation is unavailable"
            if proposal_reader:
                try:
                    proposal_reader(proposal)
                    valid = True
                    reason = "The existing backend snapshot validator passed"
                except Exception as error:
                    if getattr(error, "status_code", None) == 409:
                        valid = False
                        detail = getattr(error, "detail", "")
                        reason = (
                            detail
                            if detail
                            in {
                                "Proposal expired",
                                "Proposal stale: run the current revision again",
                                "Proposal digest mismatch",
                            }
                            else "The backend rejected the current snapshot"
                        )
            entries.append(
                {
                    "id": proposal["id"],
                    "stored_state": proposal["state"],
                    "spec_id": proposal["body"].get("spec_id"),
                    "run_id": proposal["body"].get("run_id"),
                    "revision": proposal["body"].get("revision"),
                    "expires": proposal["body"].get("expires"),
                    "snapshot_current": valid,
                    "validation_reason": reason,
                    "ready_under_snapshot_validation": valid
                    and proposal["state"] == "ready"
                    if valid is not None
                    else None,
                }
            )
        receipts = repo.list("emission", actor["email"])
        if context.spec_id or context.run_id:
            selected_digests = {
                p["body"].get("digest") for p in proposals if p["body"].get("digest")
            }
            receipts = [
                r for r in receipts if r["body"].get("digest") in selected_digests
            ]
        states = {}
        for item in entries:
            states[item["stored_state"]] = states.get(item["stored_state"], 0) + 1
        facts = {
            "proposal_count": len(entries),
            "selection": {"spec_id": context.spec_id, "run_id": context.run_id},
            "stored_state_counts": states,
            "snapshot_ready_count": sum(
                e["ready_under_snapshot_validation"] is True for e in entries
            ),
            "validation_unavailable_count": sum(
                e["snapshot_current"] is None for e in entries
            ),
            "proposals": entries[:30],
            "proposals_truncated": len(entries) > 30,
            "emission_receipt_count": len(receipts),
            "receipts": [
                {
                    "id": r["id"],
                    "stored_state": r["state"],
                    "digest": r["body"].get("digest"),
                }
                for r in receipts[:30]
            ],
            "receipts_truncated": len(receipts) > 30,
            "interpretation": "Stored approval history is distinct from current snapshot validity. Unverified snapshots must not be called ready. Receipt records do not independently verify that output files still exist.",
        }
        live_sources.append(
            source(
                scope,
                "live:manage",
                "Current authorized Manage records and proposal validation",
                facts,
                "live_manage",
                live=True,
                resources=[
                    value for value in [context.spec_id, context.run_id] if value
                ]
                + [p["id"] for p in proposals],
            )
        )
    if len(sources) > 1000:
        raise ValueError(
            "Knowledge export requires pagination; this snapshot is not complete"
        )
    return Export(
        scope=scope,
        context=context,
        sources=sources,
        live_sources=live_sources,
        capabilities={
            "business_area": context.business_area_id,
            "backend": "connected"
            if context.business_area_id == "media"
            else "product-guidance",
            "language": "en",
            "read_only": True,
            "source_count": len(sources),
        },
    )
