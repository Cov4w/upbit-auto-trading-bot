def universe(amounts):
    return sorted(
        (
            m
            for m, v in amounts.items()
            if m.startswith("KRW-") and m != "KRW-BTC" and v >= 1e10
        ),
        key=lambda m: (-amounts[m], m),
    )[:20]


def quality(book, now, notional):
    if not book or not 0 <= now - book["timestamp"] / 1000 <= 2:
        return False
    units = book["orderbook_units"]
    bid, ask = units[0]["bid_price"], units[0]["ask_price"]
    mid = (bid + ask) / 2
    if not 0 < bid <= ask or (ask - bid) / mid > 0.0015:
        return False
    return all(
        sum(
            u[s + "_price"] * u[s + "_size"]
            for u in units
            if abs(u[s + "_price"] - mid) <= mid * 0.002
        )
        >= notional * 10
        for s in ("bid", "ask")
    )
