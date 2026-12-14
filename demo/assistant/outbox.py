"""Product-side durable change feed. No model, network or Azure imports."""

from __future__ import annotations

import hashlib
import json
import time

RESOURCE_KINDS = {"dataset", "spec", "job", "proposal", "emission"}
SCHEMA = """
CREATE TABLE IF NOT EXISTS assistant_outbox (
    owner TEXT NOT NULL, kind TEXT NOT NULL, resource_id TEXT NOT NULL,
    content_hash TEXT NOT NULL, updated REAL NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0, next_attempt REAL NOT NULL DEFAULT 0,
    PRIMARY KEY(owner,kind,resource_id)
);
"""


def stable(value):
    if isinstance(value, dict):
        return {
            k: stable(v)
            for k, v in value.items()
            if k not in {"heartbeat", "pid", "updated", "lease_expires"}
        }
    if isinstance(value, list):
        return [stable(v) for v in value]
    return value


def fingerprint(obj):
    if not obj:
        return None
    value = [obj["owner"], obj["revision"], obj["state"], stable(obj["body"])]
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, default=str).encode()
    ).hexdigest()


def record_change(db, before, after):
    if after["kind"] not in RESOURCE_KINDS or fingerprint(before) == fingerprint(after):
        return
    db.execute(
        "INSERT INTO assistant_outbox(owner,kind,resource_id,content_hash,updated) VALUES(?,?,?,?,?) "
        "ON CONFLICT(owner,kind,resource_id) DO UPDATE SET content_hash=excluded.content_hash,updated=excluded.updated,attempts=0,next_attempt=0",
        (after["owner"], after["kind"], after["id"], fingerprint(after), time.time()),
    )


def pending(repo, limit=100):
    with repo.db() as db:
        rows = [
            dict(r)
            for r in db.execute(
                "SELECT * FROM assistant_outbox WHERE next_attempt<=? ORDER BY updated LIMIT ?",
                (time.time(), min(max(limit, 1), 100)),
            )
        ]
        owners = [
            r[0]
            for r in db.execute(
                "SELECT DISTINCT owner FROM objects WHERE kind IN ('dataset','spec','job','proposal','emission')"
            )
        ]
    return {"contract_version": "1.0", "changes": rows, "owners": owners}


def acknowledge(repo, entries, ok):
    with repo.db() as db:
        for item in entries:
            params = (
                item["owner"],
                item["kind"],
                item["resource_id"],
                item["content_hash"],
            )
            if ok:
                db.execute(
                    "DELETE FROM assistant_outbox WHERE owner=? AND kind=? AND resource_id=? AND content_hash=?",
                    params,
                )
            else:
                # Bounded exponential retry; only the exact attempted revision is touched.
                db.execute(
                    "UPDATE assistant_outbox SET attempts=attempts+1,next_attempt=?+MIN(300,5*(1<<MIN(attempts,6))) "
                    "WHERE owner=? AND kind=? AND resource_id=? AND content_hash=?",
                    (time.time(), *params),
                )
