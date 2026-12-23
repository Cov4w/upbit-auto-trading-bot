import time
from decimal import Decimal as D


def test_two_commits_roundtrip(engine, repo, book, monkeypatch):
    old = engine.exchange.submit

    def submit(*args):
        with repo.tx() as db:
            row = repo.active(db)[0]
            assert row["dispatch_attempted_at"] and row["state"] == "PENDING"
        return old(*args)

    monkeypatch.setattr(engine.exchange, "submit", submit)
    key = engine.place("KRW-X", "bid", 10000, 1, book, 1, 50)
    assert key
    engine.apply(key, engine.exchange.lookup(key))
    p, orders, cash, _ = repo.snapshot()
    assert not orders and abs(cash - D(989995)) < D("1e-12")
    assert not engine.place("KRW-X", "bid", 10000, 1, book, 1, 50)
    engine.place("KRW-X", "ask", p["KRW-X"]["amount"], 2, book, 1)
    assert not repo.snapshot()[0]
    with repo.tx(False) as db:
        assert db.execute("select profit_rate from trades").fetchone()[0] < 0


def test_unknown_late_cancel(engine, repo, book, monkeypatch):
    def timeout(*a):
        raise TimeoutError()

    monkeypatch.setattr(engine.exchange, "submit", timeout)
    key = engine.place("KRW-X", "bid", 40000, 1, book, 1, 50)
    assert repo.snapshot()[1][0]["state"] == "UNKNOWN"
    with repo.tx() as db:
        db.execute("update orders set created=?", (time.time() - 61,))
    engine.reconcile()
    assert repo.snapshot()[3]["reason"] == "UNRESOLVED"
    assert repo.snapshot()[1]
    data = {
        "market": "KRW-X",
        "side": "bid",
        "identifier": key,
        "uuid": "order",
        "state": "wait",
        "executed_volume": "1",
        "paid_fee": "5",
        "trades": [{"uuid": "a", "volume": "1", "funds": "10000"}],
    }
    engine.apply(key, data)
    engine.apply(key, data)
    data.update(state="cancel", executed_volume="3", paid_fee="16")
    data["trades"].append({"uuid": "b", "volume": "2", "price": "11000"})
    engine.apply(key, data)
    p, orders, cash, _ = repo.snapshot()
    assert not orders and cash == 967984 and p["KRW-X"]["amount"] == "3"
    assert p["KRW-X"]["entry_price"] == 32000 / 3


def test_dust(engine, repo, book):
    assert not engine.place("KRW-X", "bid", 5999, 1, book, 1, 10)
    engine.place("KRW-X", "bid", 6000, 1, book, 1, 10)
    qty = repo.snapshot()[0]["KRW-X"]["amount"]
    book["orderbook_units"][0]["bid_price"] = 8000
    assert not engine.place("KRW-X", "ask", qty, 2, book, 1)
    assert repo.snapshot()[0]["KRW-X"]["status"] == "DUST"
    book["orderbook_units"][0]["bid_price"] = 9000
    assert engine.place("KRW-X", "ask", qty, 3, book, 1)
    assert not repo.snapshot()[0]


def test_undispatched(engine, repo):
    with repo.tx() as db:
        db.execute(
            "insert into orders(identifier,scope,market,signal_bar,side,intent,state) values('x','paper','KRW-A',0,'bid','open','PENDING')"
        )
    engine.reconcile()
    assert not repo.snapshot()[1]


def test_rejected(engine, repo, book, monkeypatch):
    from backend.core.exchange.base import Rejected

    def fail(*args):
        raise Rejected()

    monkeypatch.setattr(engine.exchange, "submit", fail)
    engine.place("KRW-X", "bid", 10000, 1, book, 1, 10)
    assert not repo.snapshot()[1]
    with repo.tx(False) as db:
        assert db.execute("select state from orders").fetchone()[0] == "REJECTED"


def test_recover_after_dispatch(engine, repo, book, monkeypatch):
    import pytest

    from backend.core.execution.engine import ExecutionEngine

    original = engine.exchange.submit

    def crash(*args):
        original(*args)
        raise SystemExit()

    monkeypatch.setattr(engine.exchange, "submit", crash)
    with pytest.raises(SystemExit):
        engine.place("KRW-X", "bid", 10000, 1, book, 1, 50)
    assert repo.snapshot()[1][0]["dispatch_attempted_at"]
    recovered = ExecutionEngine(repo, engine.exchange)
    recovered.reconcile()
    recovered.reconcile()
    assert repo.snapshot()[0]["KRW-X"]["amount"]
    with repo.tx(False) as db:
        assert db.execute("select count(*) from fills").fetchone()[0] == 1
