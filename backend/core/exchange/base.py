import re
import time
from collections import defaultdict, deque
from decimal import Decimal
from threading import Lock
from typing import ClassVar, Protocol

import httpx


class Rejected(Exception):
    """Confirmed pre-acceptance rejection, never an ambiguous failure."""


class Exchange(Protocol):
    def submit(
        self, market: str, side: str, amount: Decimal, identifier: str
    ) -> dict: ...
    def lookup(self, identifier: str) -> dict: ...
    def cancel(self, identifier: str) -> dict: ...


class Budget:
    limits: ClassVar[dict[str, int]] = {
        "market": 10,
        "ticker": 10,
        "orderbook": 10,
        "candle": 10,
        "order": 12,
        "default": 30,
    }

    def __init__(self):
        self.lock = Lock()
        self.history = defaultdict(deque)
        self.blocked = defaultdict(float)

    def acquire(self, group):
        while True:
            with self.lock:
                now = time.monotonic()
                q = self.history[group]
                while q and q[0] <= now - 1:
                    q.popleft()
                if self.blocked[group] > now:
                    raise RuntimeError("API budget paused")
                if len(q) < self.limits[group]:
                    q.append(now)
                    return
                delay = q[0] + 1 - now
            time.sleep(max(0.001, delay))

    def observe(self, group, r):
        delay = 0
        if r.status_code in (418, 429):
            delay = max(
                60 if r.status_code == 418 else 1,
                int(r.headers.get("retry-after", "1")),
            )
        elif re.search(r"sec=0\b", r.headers.get("Remaining-Req", "")):
            delay = 1
        if delay:
            with self.lock:
                self.blocked[group] = max(self.blocked[group], time.monotonic() + delay)
        r.raise_for_status()


budget = Budget()


class Quotes:
    def __init__(self, client=None):
        self.client = client or httpx.Client(
            base_url="https://api.upbit.com/v1/", timeout=5
        )

    def get(self, path, group, **params):
        budget.acquire(group)
        r = self.client.get(path, params=params)
        budget.observe(group, r)
        data = r.json()
        if not isinstance(data, list):
            raise TypeError("invalid quotation")
        return data

    def books(self, markets):
        if not markets:
            return {}
        return {
            b["market"]: b
            for b in self.get("orderbook", "orderbook", markets=",".join(markets))
        }

    def universe(self):
        pairs = self.get("market/all", "market", is_details="true")
        allowed = {
            p["market"]
            for p in pairs
            if p["market"].startswith("KRW-")
            and p["market"] != "KRW-BTC"
            and p.get("market_event", {}).get("warning") is False
            and not any(p["market_event"].get("caution", {}).values())
        }
        return {
            r["market"]: r["acc_trade_price_24h"]
            for r in self.get("ticker/all", "ticker", quote_currencies="KRW")
            if r["market"] in allowed and r.get("market_state", "ACTIVE") == "ACTIVE"
        }
