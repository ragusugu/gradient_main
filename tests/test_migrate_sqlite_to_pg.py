"""The SQLite -> PostgreSQL copy tool reads SQLite and stays offline unless told to."""

import sqlite3
import sys
from pathlib import Path

import pytest

from scripts import migrate_sqlite_to_pg


def _make_studio_db(path: Path) -> None:
    db = sqlite3.connect(path)
    db.executescript(
        """
        CREATE TABLE objects (
            kind TEXT, id TEXT, owner TEXT, revision INTEGER DEFAULT 1,
            state TEXT, body TEXT, updated REAL, PRIMARY KEY(kind,id));
        CREATE TABLE events (
            seq INTEGER PRIMARY KEY AUTOINCREMENT, job TEXT, at REAL, body TEXT);
        CREATE TABLE assistant_outbox (
            owner TEXT NOT NULL, kind TEXT NOT NULL, resource_id TEXT NOT NULL,
            content_hash TEXT NOT NULL, updated REAL NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0, next_attempt REAL NOT NULL DEFAULT 0,
            PRIMARY KEY(owner,kind,resource_id));
        INSERT INTO objects VALUES ('spec','s1','a@example.test',1,'draft','{}',1.0);
        INSERT INTO objects VALUES ('job','j1','a@example.test',1,'complete','{}',2.0);
        INSERT INTO events(job,at,body) VALUES ('j1',1.0,'{}'),('j1',2.0,'{}');
        INSERT INTO assistant_outbox
            VALUES ('a@example.test','spec','s1','h',1.0,0,0);
        """
    )
    db.commit()
    db.close()


def test_dry_run_counts_rows_and_contacts_no_database(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = tmp_path / "studio.sqlite3"
    _make_studio_db(source)
    before = source.read_bytes()
    monkeypatch.delenv("MEDIA_DATABASE_URL", raising=False)
    monkeypatch.setattr(sys, "argv", ["migrate", "--sqlite", str(source)])

    migrate_sqlite_to_pg.main()

    out = capsys.readouterr().out
    assert "2 objects, 2 events, 1 outbox rows" in out
    assert "dry run: nothing written, no database contacted" in out
    assert source.read_bytes() == before  # the source is opened read-only


def test_missing_sqlite_file_is_a_clear_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    missing = tmp_path / "nope.sqlite3"
    monkeypatch.setattr(sys, "argv", ["migrate", "--sqlite", str(missing)])

    with pytest.raises(SystemExit) as raised:
        migrate_sqlite_to_pg.main()

    assert "SQLite file not found" in str(raised.value)


def test_apply_without_a_database_url_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "studio.sqlite3"
    _make_studio_db(source)
    monkeypatch.delenv("MEDIA_DATABASE_URL", raising=False)
    monkeypatch.setattr(sys, "argv", ["migrate", "--sqlite", str(source), "--apply"])

    with pytest.raises(SystemExit) as raised:
        migrate_sqlite_to_pg.main()

    assert "MEDIA_DATABASE_URL" in str(raised.value)
