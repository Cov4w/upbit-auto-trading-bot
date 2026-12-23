import pytest


@pytest.mark.parametrize(
    "path",
    [
        "bot/status",
        "data/balance",
        "data/positions",
        "data/history",
        "data/equity",
        "data/recommendations",
        "capital/summary",
        "capital/transactions",
        "data/statistics",
        "bot/backtest/status",
    ],
)
def test_protected(client, users, admin, path):
    uri = "/api/" + path
    assert client.get(uri).status_code == 401
    assert (
        client.get(
            uri, headers={"Authorization": "Bearer " + users["reader"]}
        ).status_code
        == 403
    )
    assert client.get(uri, headers=admin).status_code == 200


def test_login(client, admin):
    assert client.post("/api/auth/register", json={}).status_code == 403
    data = client.post(
        "/api/auth/login", data={"username": "admin", "password": "test-pass"}
    ).json()
    assert data["token"]["access_token"] and data["user"]["is_admin"]
    assert client.get("/api/auth/me", headers=admin).json()["username"] == "admin"
    assert (
        client.post(
            "/api/bot/config", headers=admin, json={"use_dynamic_sizing": True}
        ).status_code
        == 409
    )
    assert client.post("/api/bot/retrain", headers=admin).status_code == 409
    assert (
        client.get("/api/data/positions", headers=admin).json()["data"]["positions"]
        == []
    )
    assert (
        client.get("/api/bot/status", headers=admin).json()["trading_mode"] == "paper"
    )


@pytest.mark.parametrize(
    "path",
    [
        "bot/start",
        "bot/stop",
        "bot/retrain",
        "bot/config",
        "capital/deposit",
        "bot/halt/reset",
    ],
)
def test_mutation_auth(client, path):
    assert client.post("/api/" + path, json={}).status_code == 401


def test_config_contract(client, admin):
    path = "/api/bot/config"
    assert (
        client.post(path, headers=admin, json={"trade_amount": 5000}).status_code == 422
    )
    assert client.post(path, headers=admin, json={"trade_amount": 12000}).json()[
        "data"
    ]["updated"] == {"trade_amount": 12000}
    assert client.get("/api/bot/status", headers=admin).json()["trade_amount"] == 12000
    assert (
        client.post(path, headers=admin, json={"trade_amount": 100000}).status_code
        == 200
    )
