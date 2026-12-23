def features(bars, btc):
    if len(bars) < 25 or len(btc) < 25:
        raise ValueError("insufficient bars")
    last = bars[-1]["close"]
    atr = (
        sum(
            max(b["high"], p["close"]) - min(b["low"], p["close"])
            for p, b in zip(bars[-15:-1], bars[-14:])
        )
        / 14
    )
    changes = [b["close"] - p["close"] for p, b in zip(bars[-15:-1], bars[-14:])]
    return {
        "rs": last / bars[-25]["close"] - btc[-1]["close"] / btc[-25]["close"],
        "atr_pct": atr / last,
        "breakout": last / max(b["high"] for b in bars[-25:-1]) - 1,
        "rsi": 100 * sum(max(c, 0) for c in changes) / (sum(map(abs, changes)) or 1),
    }
