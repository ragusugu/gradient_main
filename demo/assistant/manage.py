"""Explicit setup/diagnostic commands. Never print credentials or user content."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from demo.assistant.catalog import source
from demo.assistant.settings import Settings
from demo.assistant.storage import BlobArchive, public_scope


def archive_public(config: Settings):
    from azure.identity import AzureCliCredential
    from azure.storage.blob import BlobServiceClient

    root = Path(__file__).resolve().parents[2]
    credential = AzureCliCredential(
        subscription=config.values.get("ASSISTANT_AZURE_SUBSCRIPTION")
    )
    container = BlobServiceClient(
        config.values["ASSISTANT_BLOB_ACCOUNT_URL"], credential=credential
    ).get_container_client(
        config.values.get("ASSISTANT_BLOB_CONTAINER", "assistant-knowledge")
    )
    archive = BlobArchive(container)
    registry = json.loads((root / "knowledge/catalog.json").read_text())
    items = [
        source(
            public_scope("product"),
            "product:guide",
            "Product and business guide",
            (root / "knowledge/product-guide.md").read_text(),
            "product_guide",
        )
    ]
    for area in registry["business_areas"]:
        items.append(
            source(
                public_scope(area["id"]),
                "area:" + area["id"],
                area["name"] + " definitions",
                area,
                "business_definitions",
            )
        )
    keys = [archive.put(item) for item in items]
    for key in keys:
        raw = container.download_blob(key).readall()
        if not json.loads(raw).get("text"):
            raise ValueError("Archived source verification failed")
    return {
        "verified_sources": len(keys),
        "container": "assistant-knowledge",
        "sample_blob": keys[0],
        "anonymous_access": False,
    }


def migrate(config: Settings):
    import psycopg
    from psycopg import sql
    from psycopg.conninfo import conninfo_to_dict

    target = conninfo_to_dict(config.values["ASSISTANT_DATABASE_URL"])
    admin = config.values.get("ASSISTANT_ADMIN_DATABASE_URL")
    if not admin:
        raise ValueError("Administrator DSN is required only for init-db")
    admin_target = conninfo_to_dict(admin)
    if any(
        not target.get(key) or target.get(key) != admin_target.get(key)
        for key in ["host", "dbname"]
    ):
        raise ValueError(
            "Administrator and runtime DSNs must identify the same host and database"
        )
    role = target["user"]
    if role != "media_assistant":
        raise ValueError("Use the dedicated media_assistant role")
    if not target.get("password"):
        raise ValueError("Dedicated database credentials are required")
    with psycopg.connect(admin) as connection:
        cursor = connection.cursor()
        cursor.execute("CREATE EXTENSION IF NOT EXISTS vector")
        cursor.execute(
            "SELECT rolsuper,rolbypassrls FROM pg_roles WHERE rolname=%s", (role,)
        )
        existing = cursor.fetchone()
        if existing and any(existing):
            raise ValueError("Assistant role must not bypass RLS")
        if not existing:
            cursor.execute(
                sql.SQL(
                    "CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS PASSWORD {}"
                ).format(sql.Identifier(role), sql.Literal(target["password"]))
            )
        cursor.execute(
            "SELECT pg_get_userbyid(nspowner) FROM pg_namespace WHERE nspname='assistant'"
        )
        owner = cursor.fetchone()
        if owner and owner[0] != role:
            raise ValueError("Existing assistant schema has a different owner")
        cursor.execute(
            sql.SQL("CREATE SCHEMA IF NOT EXISTS assistant AUTHORIZATION {}").format(
                sql.Identifier(role)
            )
        )
        cursor.execute(
            sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                sql.Identifier(target["dbname"]), sql.Identifier(role)
            )
        )
        cursor.execute(
            sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(sql.Identifier(role))
        )
    # Use the dedicated owner's credentials, as in the verified Azure bootstrap.
    with psycopg.connect(config.values["ASSISTANT_DATABASE_URL"]) as connection:
        cursor = connection.cursor()
        schema = (Path(__file__).parent / "schema.sql").read_text()
        prefix = "CREATE SCHEMA IF NOT EXISTS assistant;"
        if not schema.startswith(prefix):
            raise ValueError("Unexpected migration format")
        cursor.execute(schema[len(prefix) :])
    # Runtime credentials are checked separately and do not need database CREATE.
    from demo.assistant.storage import PostgresStore

    store = PostgresStore(config.values["ASSISTANT_DATABASE_URL"])
    try:
        store.initialize()
    finally:
        store.close()
    return {"schema": "assistant", "role": role, "vector_extension": True, "rls": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["archive-public", "init-db", "check"])
    args = parser.parse_args()
    config = Settings.load()
    engine = None
    try:
        if args.action == "archive-public":
            result = archive_public(config)
        elif args.action == "init-db":
            result = migrate(config)
        else:
            engine = config.build()
            result = {
                "ready": True,
                "embedding_profile": engine.embeddings.profile.fingerprint,
                "chat_backend": config.values.get(
                    "ASSISTANT_CHAT_BACKEND", "foundry-gpt"
                ),
                "chat_deployment": config.values.get(
                    "ASSISTANT_CHAT_DEPLOYMENT", "gradient-gpt-6-1-sol"
                ),
            }
        print(json.dumps(result))
    except Exception as error:
        print(
            json.dumps(
                {
                    "ok": False,
                    "error_type": type(error).__name__,
                    "action": args.action,
                    "detail": "Check configuration and administrator setup; credentials omitted",
                }
            )
        )
        raise SystemExit(1) from None
    finally:
        if engine is not None:
            engine.store.close()


if __name__ == "__main__":
    main()
