import sqlite3

import pytest

from backend.core.data.migrate import migrate


def test_two_sources(tmp_path):
    a, b = tmp_path / "a.db", tmp_path / "b.db"
    for path, status in [(a, "open"), (b, "closed")]:
        with sqlite3.connect(path) as db:
            db.execute(
                "create table trades(id integer primary key,ticker,timestamp,entry_price,status)"
            )
            db.execute("insert into trades values(1,'X','now',1,?)", (status,))
    for _ in range(2):
        migrate(a, [a, b])
    with sqlite3.connect(a) as db:
        assert sorted(x[0] for x in db.execute("select status from trades")) == [
            "legacy",
            "legacy_unverified",
        ]
        assert db.execute("pragma integrity_check").fetchone()[0] == "ok"
    assert list(tmp_path.glob("*.backup-*"))


def test_rollback(tmp_path):
    bad = tmp_path / "bad.db"
    bad.write_bytes(b"broken")
    with pytest.raises(sqlite3.DatabaseError):
        migrate(bad, [])
    assert bad.read_bytes() == b"broken"


def test_migration_respects_lock(tmp_path):
    import fcntl

    path = tmp_path / "ledger.db"
    with path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with pytest.raises(BlockingIOError):
            migrate(path, [])
    assert not path.exists()
