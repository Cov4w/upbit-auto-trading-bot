from backend.core.risk.risk_manager import mark, size


def test_limits():
    assert size(100000, 0, 100000, 99999, 1, 100, 0) == 20000
    assert not size(100000, 55000, 100000, 99999, 1, 100, 1)
    assert not size(100000, 0, 100000, 99999, 1, 100, 3)


def test_halts():
    s = {}
    mark(s, 0, 100)
    assert not mark(s, 1, 120, 20)
    assert mark(s, 2, 116) == "DAILY"
    assert mark(s, 3, 100) == "MDD"
    assert (
        mark({"losses": 5, "day": "x", "index": 1, "last": 100, "peak": 1}, 4, 100)
        == "STREAK"
    )


def test_persistent_halt_reopen(repo):
    from backend.core.data.repository import Repository
    from backend.core.risk.risk_manager import halt

    with repo.tx() as db:
        halt(repo, db, "MDD", 100)
    reopened = Repository(repo.path)
    with reopened.tx(False) as db:
        assert not reopened.get(db, "running")
        assert reopened.get(db, "halt") == {"reason": "MDD", "ts": 100}
