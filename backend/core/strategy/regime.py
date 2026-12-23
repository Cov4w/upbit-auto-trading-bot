def regime(days, btc5):
    if len(days) < 20 or btc5 is None:
        return "UNKNOWN"
    mean = sum(days[-20:]) / 20
    if btc5 <= -0.03 or days[-1] < mean:
        return "BEAR"
    return "BULL" if days[-1] > mean else "NEUTRAL"
