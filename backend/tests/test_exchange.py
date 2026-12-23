import json
from decimal import Decimal

import httpx
import pytest

from backend.core.exchange.base import Budget
from backend.core.exchange.upbit import UpbitExchange


@pytest.mark.parametrize(
    "side,typ,key,absent",
    [("bid", "price", "price", "volume"), ("ask", "market", "volume", "price")],
)
def test_payload(side, typ, key, absent):
    def mock(req):
        body = json.loads(req.content)
        assert req.headers["authorization"].startswith("Bearer ")
        assert (
            body["identifier"] == "abc"
            and body[key] == "12345"
            and absent not in body
            and body["ord_type"] == typ
        )
        return httpx.Response(200, json={"uuid": "a"})

    with httpx.Client(
        base_url="https://mock.invalid/", transport=httpx.MockTransport(mock)
    ) as c:
        assert (
            UpbitExchange("mock", "secret", c).submit(
                "KRW-X", side, Decimal(12345), "abc"
            )["uuid"]
            == "a"
        )


def test_budget():
    budget = Budget()
    with pytest.raises(httpx.HTTPStatusError):
        budget.observe(
            "ticker",
            httpx.Response(429, request=httpx.Request("GET", "https://mock.invalid")),
        )
    with pytest.raises(RuntimeError):
        budget.acquire("ticker")
    budget.acquire("order")


def test_empty_is_distinct():
    with httpx.Client(
        base_url="https://mock.invalid/",
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json=[])),
    ) as c:
        assert UpbitExchange("mock", "secret", c).balances() == {}
