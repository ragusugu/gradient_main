"""Copy the Media Studio's SQLite state into the PostgreSQL it is configured for.

Reads runs/media-studio/studio.sqlite3 read-only. Nothing is written, and no
database is contacted, unless --apply is given. With --apply the target comes
from MEDIA_DATABASE_URL in the environment (or --env-file); this script never
fetches, prints or stores that credential.

Idempotent and all-or-nothing (one transaction):
  * objects / assistant_outbox: INSERT ... ON CONFLICT DO NOTHING
  * events: a job's events are copied only if PostgreSQL has none for that job;
    seq is left to the identity column so existing rows are never touched.

The tables must already exist: the app's runtime only verifies them, and DDL is
owned by provisioning (see docs/media/ASSISTANT_AZURE_CONNECTION_REVIEW.sql).
"""

import argparse
import json
import os
import sqlite3
import sys
from itertools import groupby
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SQLITE = ROOT / "runs/media-studio/studio.sqlite3"
# The advisory lock demo/media_api/repository.py takes around each transaction.
APP_LOCK = 724701614283


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--sqlite", type=Path, default=DEFAULT_SQLITE)
    parser.add_argument(
        "--apply", action="store_true", help="write to PostgreSQL (default: dry run)"
    )
    parser.add_argument(
        "--env-file",
        type=Path,
        help="read MEDIA_DATABASE_URL from this file (one JSON-quoted KEY=value "
        "line, as deploy/vm/keyvault_env.py writes it) if it is not in the environment",
    )
    args = parser.parse_args()
    if not args.sqlite.is_file():
        sys.exit(f"SQLite file not found: {args.sqlite} (pass --sqlite PATH)")

    source = sqlite3.connect(f"file:{args.sqlite}?mode=ro", uri=True)
    objects = source.execute(
        "SELECT kind,id,owner,revision,state,body,updated FROM objects ORDER BY kind,id"
    ).fetchall()
    events = source.execute("SELECT job,at,body FROM events ORDER BY seq").fetchall()
    outbox = source.execute(
        "SELECT owner,kind,resource_id,content_hash,updated,attempts,next_attempt "
        "FROM assistant_outbox"
    ).fetchall()
    print(
        f"source {args.sqlite}: {len(objects)} objects, {len(events)} events, "
        f"{len(outbox)} outbox rows"
    )

    if not args.apply:
        print("dry run: nothing written, no database contacted")
        return

    url = os.environ.get("MEDIA_DATABASE_URL", "").strip()
    if not url and args.env_file:
        for line in args.env_file.read_text().splitlines():
            key, _, raw = line.partition("=")
            if key == "MEDIA_DATABASE_URL":
                url = json.loads(raw).strip()
    if not url:
        sys.exit("MEDIA_DATABASE_URL is not set")

    import psycopg  # imported late so a dry run needs no driver

    with psycopg.connect(url, connect_timeout=10) as db:  # commit on success
        db.execute("SET LOCAL lock_timeout = '20s'")
        db.execute("SET LOCAL statement_timeout = '60s'")
        db.execute("SELECT pg_advisory_xact_lock(%s)", (APP_LOCK,))

        added = skipped = 0
        for row in objects:
            cur = db.execute(
                "INSERT INTO objects(kind,id,owner,revision,state,body,updated) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (kind,id) DO NOTHING",
                tuple(row),
            )
            added += cur.rowcount
            skipped += 1 - cur.rowcount
        print(f"objects: {added} added, {skipped} already present")

        added = skipped = 0
        for job, rows in groupby(events, key=lambda r: r[0]):
            batch = list(rows)
            exists = db.execute(
                "SELECT 1 FROM events WHERE job IS NOT DISTINCT FROM %s LIMIT 1",
                (job,),
            ).fetchone()
            if exists:
                skipped += len(batch)
                continue
            for _, at, body in batch:
                db.execute(
                    "INSERT INTO events(job,at,body) VALUES (%s,%s,%s)",
                    (job, at, body),
                )
                added += 1
        print(f"events: {added} added, {skipped} skipped (job already has events)")

        added = skipped = 0
        for row in outbox:
            cur = db.execute(
                "INSERT INTO assistant_outbox"
                "(owner,kind,resource_id,content_hash,updated,attempts,next_attempt) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT (owner,kind,resource_id) DO NOTHING",
                tuple(row),
            )
            added += cur.rowcount
            skipped += 1 - cur.rowcount
        print(f"assistant_outbox: {added} added, {skipped} already present")
    print("committed")


if __name__ == "__main__":
    main()
