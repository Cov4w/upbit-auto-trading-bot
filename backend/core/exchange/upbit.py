import hashlib
import uuid
from urllib.parse import unquote, urlencode

from jose import jwt

from .base import Quotes, Rejected, budget


class UpbitExchange(Quotes):
    def __init__(self, access, secret, client=None):
        if not access or not secret:
            raise ValueError("missing credentials")
        super().__init__(client)
        self.access = access
        self.secret = secret

    def _request(self, method, path, **params):
        group = "order" if method == "POST" else "default"
        budget.acquire(group)
        claims = {"access_key": self.access, "nonce": str(uuid.uuid4())}
        if params:
            query = unquote(urlencode(params))
            claims.update(
                query_hash=hashlib.sha512(query.encode()).hexdigest(),
                query_hash_alg="SHA512",
            )
        token = jwt.encode(claims, self.secret, algorithm="HS512")
        r = self.client.request(
            method,
            path,
            headers={"Authorization": "Bearer " + token},
            **{"json" if method == "POST" else "params": params},
        )
        if (
            method == "POST"
            and r.status_code == 400
            and r.json().get("error", {}).get("name")
            in {
                "under_min_total_bid",
                "under_min_total_ask",
                "insufficient_funds_bid",
                "insufficient_funds_ask",
            }
        ):
            raise Rejected()
        budget.observe(group, r)
        return r.json()

    def balances(self):
        rows = self._request("GET", "accounts")
        if not isinstance(rows, list):
            raise TypeError("invalid balances")
        return {r["currency"]: (r["balance"], r["locked"]) for r in rows}

    def chance(self, market):
        return self._request("GET", "orders/chance", market=market)

    def submit(self, market, side, amount, identifier):
        if side not in ("bid", "ask"):
            raise ValueError(side)
        spec = (
            {"ord_type": "price", "price": format(amount, "f")}
            if side == "bid"
            else {"ord_type": "market", "volume": format(amount, "f")}
        )
        return self._request(
            "POST", "orders", market=market, side=side, identifier=identifier, **spec
        )

    def lookup(self, identifier):
        return self._request("GET", "order", identifier=identifier)

    def cancel(self, identifier):
        return self._request("DELETE", "order", identifier=identifier)
