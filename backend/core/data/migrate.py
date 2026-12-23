"""Offline only. Keep original backups alongside source files."""

import fcntl
import hashlib
import os
import sqlite3
import tempfile
import time
from contextlib import closing
from pathlib import Path

from backend.config import ROOT, settings

from .repository import Repository, encode


def migrate(target, sources):
    target = Path(target).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    with (
        target.with_suffix(".lock").open("a") as lease,
        tempfile.TemporaryDirectory(dir=target.parent) as temp,
    ):
        fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
        path = Path(temp) / "next.db"
        repo = Repository(path, "migration", 0)
        for source in dict.fromkeys([target, *(Path(p).resolve() for p in sources)]):
            if not source.exists():
                continue
            if any(
                Path(str(source) + suffix).exists()
                for suffix in ("-wal", "-journal", "-shm")
            ):
                raise RuntimeError("Stop writers and checkpoint before migration")
            backup = source.with_suffix(".db.backup-" + str(time.time_ns()))
            with (
                closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as old,
                closing(sqlite3.connect(backup)) as snap,
            ):
                old.backup(snap)
                if snap.execute("pragma integrity_check").fetchone()[0] != "ok":
                    raise ValueError("corrupt database")
                cols = {r[1] for r in snap.execute("pragma table_info(trades)")}
                if "scope" in cols:
                    if (
                        snap.execute(
                            "SELECT max(version) FROM schema_migrations"
                        ).fetchone()[0]
                        != 1
                    ):
                        raise ValueError("unknown version")
                    if source != target:
                        raise ValueError("second active ledger")
                    with closing(sqlite3.connect(path)) as dest:
                        snap.backup(dest)
                    continue
                if not {"id", "ticker", "timestamp", "status", "entry_price"} <= cols:
                    raise ValueError("unsupported schema")
                digest = hashlib.sha256(backup.read_bytes()).hexdigest()
                snap.row_factory = sqlite3.Row
                with repo.tx() as db:
                    for r in snap.execute("SELECT * FROM trades"):
                        t = dict(r)
                        if db.execute(
                            "SELECT 1 FROM import_map WHERE source=? AND old_id=?",
                            (digest, t["id"]),
                        ).fetchone():
                            continue
                        state = (
                            "legacy_unverified" if t["status"] == "open" else "legacy"
                        )
                        key = db.execute(
                            "INSERT INTO trades(scope,ticker,timestamp,entry_price,status,raw) VALUES(?,?,?,?,?,?)",
                            (
                                "legacy",
                                t["ticker"],
                                t["timestamp"],
                                t["entry_price"],
                                state,
                                encode(t),
                            ),
                        ).lastrowid
                        db.execute(
                            "INSERT INTO import_map VALUES(?,?,?)",
                            (digest, t["id"], key),
                        )
                    if (
                        db.execute(
                            "select count(*) from import_map where source=?", (digest,)
                        ).fetchone()[0]
                        != snap.execute("select count(*) from trades").fetchone()[0]
                    ):
                        raise ValueError("row mismatch")
        with repo.tx() as db:
            if (
                db.execute("pragma integrity_check").fetchone()[0] != "ok"
                or db.execute("pragma foreign_key_check").fetchall()
            ):
                raise ValueError("invalid output")
        os.replace(path, target)


if __name__ == "__main__":
    migrate(
        settings.trade_db_path,
        [ROOT / "backend/data/trade_memory.db", ROOT / "data/trade_memory.db"],
    )
