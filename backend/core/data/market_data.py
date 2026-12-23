import json
import time
from datetime import UTC, datetime

from .repository import encode

STEP = {"day": 86400, **{f"minute{i}": 60 * i for i in (1, 3, 5, 10, 15, 30, 60, 240)}}


def iso(ts):
    return datetime.fromtimestamp(ts, UTC).isoformat()


def candles(repo, exchange, market, unit, count, end=None, replay=False):
    step = STEP[unit]
    end = int(time.time() if end is None else end) // step * step
    start = end - count * step
    path = "candles/days" if unit == "day" else "candles/minutes/" + unit[6:]
    with repo.tx(False) as db:
        found = {
            r[0]: json.loads(r[1])
            for r in db.execute(
                "SELECT ts,payload FROM candles WHERE market=? AND unit=? AND ts>=? AND ts<? AND received<=?",
                (market, unit, start, end, time.time() if not replay else end),
            )
        }
    cursor = end
    while cursor > start and not replay:
        if cursor - step in found:
            cursor -= step
            continue
        rows = exchange.get(
            path,
            "candle",
            market=market,
            count=min(200, (cursor - start) // step),
            to=iso(cursor),
        )
        received = time.time()
        prev = cursor
        with repo.tx() as db:
            for r in rows:
                ts = int(
                    datetime.fromisoformat(r["candle_date_time_utc"])
                    .replace(tzinfo=UTC)
                    .timestamp()
                )
                if ts >= prev or ts + step > received:
                    continue
                cursor = min(cursor, ts)
                b = {
                    "ts": ts,
                    "open": r["opening_price"],
                    "high": r["high_price"],
                    "low": r["low_price"],
                    "close": r["trade_price"],
                    "volume": r["candle_acc_trade_volume"],
                    "value": r["candle_acc_trade_price"],
                }
                db.execute(
                    "INSERT OR IGNORE INTO candles VALUES(?,?,?,?,?)",
                    (market, unit, ts, received, encode(b)),
                )
                found[ts] = b
        if cursor == prev:
            break
    return [found[t] for t in range(start, end, step) if t in found]


def confirmed(*args, **kwargs):
    rows = candles(*args, **kwargs)
    if len(rows) != args[4]:
        raise ValueError("missing candle")
    return rows
