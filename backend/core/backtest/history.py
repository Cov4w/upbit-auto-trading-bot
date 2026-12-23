"""Build an explicitly approximate replay using public hourly candles only."""

import time

from ..data.market_data import candles


def public_frames(repo, quotes, markets, days, end=None):
    end = int(end or time.time()) // 3600 * 3600
    count = (days + 21) * 24
    start = end - count * 3600
    frames = [{"ts": ts, "bars": {}} for ts in range(start, end, 3600)]
    for m in sorted({"KRW-BTC", *markets}):
        if not m.startswith("KRW-") or not m[4:].isalnum():
            raise ValueError("KRW market code required")
        for row in candles(repo, quotes, m, "minute60", count, end):
            frames[(row["ts"] - start) // 3600]["bars"][m] = row
    return frames
