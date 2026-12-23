import os
import socket
import tempfile
import time
from pathlib import Path

import pytest

temp = tempfile.TemporaryDirectory()
os.environ.update(
    TRADING_MODE="paper",
    TRADE_DB_PATH=str(Path(temp.name) / "test.db"),
    JWT_SECRET_KEY="x" * 48,
    ALLOW_PUBLIC_REGISTRATION="false",
    UPBIT_ACCESS_KEY="",
    UPBIT_SECRET_KEY="",
    TRADE_AMOUNT="100000",
    INITIAL_CASH="1000000",
)
from fastapi.testclient import TestClient

from backend.core.auth import create_access_token, get_password_hash
from backend.core.data.repository import Repository
from backend.core.database import user_db
from backend.core.exchange.paper import PaperExchange
from backend.core.execution.engine import ExecutionEngine
from backend.main import app


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def block(*a, **kw):
        raise AssertionError("Network disabled")

    monkeypatch.setattr(socket.socket, "connect", block)


@pytest.fixture(scope="session")
def users():
    for name in ["admin", "reader"]:
        user_db.create_user(
            name,
            name + "@example.com",
            get_password_hash("test-pass"),
            is_admin=name == "admin",
        )
    return {name: create_access_token({"sub": name}) for name in ["admin", "reader"]}


@pytest.fixture
def client(users):
    with TestClient(app) as c:
        yield c


@pytest.fixture
def admin(users):
    return {"Authorization": "Bearer " + users["admin"]}


@pytest.fixture
def repo(tmp_path):
    r = Repository(tmp_path / "test.db")
    with r.tx() as db:
        r.put(db, "running", True)
        r.put(db, "generation", 1)
    return r


@pytest.fixture
def book():
    return {
        "market": "KRW-X",
        "timestamp": time.time() * 1000,
        "orderbook_units": [
            {"ask_price": 10001, "bid_price": 10000, "ask_size": 1000, "bid_size": 1000}
        ],
    }


@pytest.fixture
def engine(repo, book):
    ex = PaperExchange(repo)
    ex.quotes = {"KRW-X": book}
    yield ExecutionEngine(repo, ex)
    ex.client.close()
