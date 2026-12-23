def reject(f, regime):
    if regime != "BULL":
        return "REGIME"
    if f["rs"] <= 0:
        return "RS"
    if f["breakout"] <= 0:
        return "BREAKOUT"
    if f["atr_pct"] <= 0:
        return "ATR"


def trail(p, high, fee=0.0005, impact=0.001):
    p["high"] = max(p["high"], high)
    p["stop"] = max(p["stop"], p["high"] - 3 * p["atr"])
    if p["high"] >= p["entry_price"] + 2 * p["atr"]:
        p["stop"] = max(
            p["stop"], p["entry_price"] * (1 + fee) / ((1 - fee) * (1 - impact))
        )


def exit_reason(p, bid, now, change5):
    if bid <= p["stop"]:
        return "STOP"
    if now - p["opened"] >= 48 * 3600:
        return "TIME"
    if change5 is not None and change5 <= -0.05:
        return "CRASH"
