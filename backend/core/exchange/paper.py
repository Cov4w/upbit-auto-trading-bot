import time
from decimal import Decimal as D

from .base import Quotes


class PaperExchange(Quotes):
    def __init__(self, repo, client=None):
        super().__init__(client)
        self.repo = repo
        self.quotes = {}

    def submit(self, market, side, amount, identifier):
        book = self.quotes[market]
        if not 0 <= time.time() - book["timestamp"] / 1000 <= 2:
            raise ValueError("stale quote")
        buy = side == "bid"
        edge = "ask" if buy else "bid"
        remaining = amount
        trades = []
        for i, unit in enumerate(book["orderbook_units"]):
            price = D(str(unit[edge + "_price"])) * (D("1.001") if buy else D(".999"))
            qty = min(
                D(str(unit[edge + "_size"])), remaining / price if buy else remaining
            )
            if qty <= 0:
                break
            funds = price * qty
            trades.append(
                {
                    "uuid": str(i),
                    "price": str(price),
                    "volume": str(qty),
                    "funds": str(funds),
                }
            )
            remaining -= funds if buy else qty
            if remaining <= D("1e-12"):
                break
        result = {
            "uuid": identifier,
            "identifier": identifier,
            "market": market,
            "side": side,
            "trades": trades,
            "executed_volume": str(sum(D(t["volume"]) for t in trades)),
            "paid_fee": str(sum(D(t["funds"]) for t in trades) * D(".0005")),
            "state": "done" if remaining <= D("1e-12") else "cancel",
        }
        with self.repo.tx() as db:
            if self.repo.get(db, "sim:" + identifier):
                raise ValueError("duplicate")
            self.repo.put(db, "sim:" + identifier, result)
        return result

    def lookup(self, identifier):
        with self.repo.tx(False) as db:
            return self.repo.get(db, "sim:" + identifier)

    cancel = lookup
