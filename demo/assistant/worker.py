"""Separate index worker: versioned HTTP exports, durable product outbox, retries."""

from __future__ import annotations

import argparse
import json
import logging
import threading
import time
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import httpx

from demo.assistant.models import Context, Export, Scope, digest
from demo.assistant.security import sign
from demo.assistant.settings import Settings

LOG = logging.getLogger("assistant.indexer")


@lru_cache(maxsize=2)
def blob_container(account, container, subscription, mode):
    from azure.identity import AzureCliCredential, ManagedIdentityCredential
    from azure.storage.blob import BlobServiceClient

    identity = (
        ManagedIdentityCredential()
        if mode == "managed-identity"
        else AzureCliCredential(subscription=subscription)
    )
    return BlobServiceClient(account, credential=identity).get_container_client(
        container
    )


def archive_large_records(config, product, owner, knowledge):
    from azure.core.exceptions import ResourceExistsError
    from azure.storage.blob import ContentSettings

    for source in knowledge.sources:
        reference = source.metadata.get("raw_snapshot")
        if not reference:
            continue
        container = blob_container(
            config.values["ASSISTANT_BLOB_ACCOUNT_URL"],
            config.values.get("ASSISTANT_BLOB_CONTAINER", "assistant-knowledge"),
            config.values.get("ASSISTANT_AZURE_SUBSCRIPTION"),
            config.values.get("ASSISTANT_AZURE_AUTH", "cli"),
        )
        key = f"raw/{source.scope.partition}/{source.storage_id}/{reference['content_hash']}.json"
        client = container.get_blob_client(key)
        if client.exists():
            if (
                client.get_blob_properties().metadata.get("sha256")
                != reference["content_hash"]
            ):
                raise ValueError("Raw snapshot hash conflict")
            continue
        value = call(
            config,
            product,
            "/api/media/assistant/internal/resource",
            {"owner_email": owner, **reference},
        )
        if (
            Scope.model_validate(value["scope"]).partition != source.scope.partition
            or digest(value["record"]) != reference["content_hash"]
        ):
            raise PermissionError("Raw snapshot does not match its authorized export")
        raw = json.dumps(
            value["record"], sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode()
        try:
            container.upload_blob(
                key,
                raw,
                overwrite=False,
                metadata={"sha256": reference["content_hash"]},
                content_settings=ContentSettings(content_type="application/json"),
            )
        except ResourceExistsError:
            if (
                client.get_blob_properties().metadata.get("sha256")
                != reference["content_hash"]
            ):
                raise ValueError("Raw snapshot hash conflict") from None


def call(config: Settings, base: str, path: str, value: dict):
    raw = json.dumps(value, separators=(",", ":")).encode()
    with httpx.Client(timeout=180, trust_env=False) as client:
        response = client.post(
            base.rstrip("/") + path,
            content=raw,
            headers={
                "X-Assistant-Delegation": sign(config.secret, raw, audience=path),
                "Content-Type": "application/json",
            },
        )
    response.raise_for_status()
    return response.json()


def cycle(config: Settings, *, bootstrap: bool = False, engine=None):
    # Background indexing owns its model client and budget in this process.
    engine = engine or config.build()
    product = config.values.get("ASSISTANT_PRODUCT_URL", "http://127.0.0.1:8010")
    prefix = "/api/media/assistant/internal"
    changes = call(config, product, prefix + "/changes", {})
    if changes["contract_version"].split(".")[0] != "1":
        raise ValueError("Unsupported change feed")
    groups = defaultdict(list)
    for item in changes["changes"]:
        groups[item["owner"]].append(item)
    if bootstrap:
        for owner in changes["owners"]:
            groups.setdefault(owner, [])
    total = {
        "owners": 0,
        "new_vectors": 0,
        "reused_vectors": 0,
        "skipped_sources": 0,
        "failures": 0,
    }
    for owner, entries in groups.items():
        ok = False
        try:
            knowledge = Export.model_validate(
                call(
                    config,
                    product,
                    prefix + "/export",
                    {
                        "owner_email": owner,
                        "context": Context(business_area_id="media").model_dump(),
                    },
                )
            )
            archive_large_records(config, product, owner, knowledge)
            result = engine.index(knowledge)
            for key in ["new_vectors", "reused_vectors", "skipped_sources"]:
                total[key] += result[key]
            total["owners"] += 1
            ok = True
        except Exception as error:
            total["failures"] += 1
            LOG.warning(
                "Resource scope indexing failed (%s); embedding tokens used=%s, remaining=%s",
                type(error).__name__,
                engine.embeddings.input_tokens,
                engine.embeddings.remaining_tokens,
            )
        finally:
            if entries:
                identifiers = [
                    {
                        key: item[key]
                        for key in ["owner", "kind", "resource_id", "content_hash"]
                    }
                    for item in entries
                ]
                call(
                    config,
                    product,
                    prefix + "/acknowledge",
                    {"entries": identifiers, "ok": ok},
                )
    # Reconcile product definitions, including runtime contracts, even without writes.
    if bootstrap:
        root = Path(__file__).resolve().parents[2]
        catalog = json.loads((root / "knowledge/catalog.json").read_text())
        for area in ["product", *[a["id"] for a in catalog["business_areas"]]]:
            try:
                knowledge = call(
                    config,
                    product,
                    prefix + "/export",
                    {
                        "owner_email": "assistant-catalog@system.invalid",
                        "context": Context(business_area_id=area).model_dump(),
                    },
                )
                result = engine.index(Export.model_validate(knowledge))
                for key in ["new_vectors", "reused_vectors", "skipped_sources"]:
                    total[key] += result[key]
            except Exception:
                total["failures"] += 1
    return total


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("azure").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    config = Settings.load()
    stop = threading.Event()
    last_reconcile = 0.0
    engine = None
    try:
        while not stop.is_set():
            bootstrap = time.monotonic() - last_reconcile > 60
            try:
                if engine is None:
                    engine = config.build()
                result = cycle(config, bootstrap=bootstrap, engine=engine)
                if bootstrap:
                    last_reconcile = time.monotonic()
                if result["owners"] or bootstrap:
                    result["embedding_input_tokens"] = engine.embeddings.input_tokens
                    result["embedding_calls"] = engine.embeddings.calls
                    LOG.info("Index cycle complete: %s", result)
                if args.once:
                    raise SystemExit(1 if result["failures"] else 0)
            except Exception as error:
                # Provider/HTTP exception messages may contain credentials or source text.
                LOG.error(
                    "Index cycle failed (%s); pending changes remain queued",
                    type(error).__name__,
                )
                if args.once:
                    raise SystemExit(1) from None
            stop.wait(5)
    except KeyboardInterrupt:
        stop.set()
    finally:
        if engine is not None:
            engine.store.close()


if __name__ == "__main__":
    main()
