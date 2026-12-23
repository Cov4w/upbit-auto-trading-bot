"""Chronological replay of UTC hourly frames. Signal uses only the preceding closed window."""

import json
from collections import defaultdict

from ..data.features import features
from ..risk.risk_manager import mark, size
from ..strategy.regime import regime
from ..strategy.selector import quality, universe
from ..strategy.signals import exit_reason, reject, trail
from .gates import passes
from .metrics import metrics


def run(frames, cash=1000000, cap=100000, mult=1, warmup=0):
    fee = 0.0005 * mult
    slip = 0.001 * mult
    held = {}
    history = defaultdict(list)
    daily = []
    points = []
    pnls = []
    returns = []
    risk = {}
    stopped = None
    start = frames[warmup]["ts"]
    previous = frames[0]["ts"] - 3600
    folds = []
    fold_start = start
    fold_cash = cash
    fold_pnl = 0
    warmed = False

    def roll_forward(end):
        nonlocal fold_start, fold_cash, fold_pnl
        if end <= fold_start:
            return
        final = points[-1][1]
        folds.append(
            {
                "start": fold_start,
                "end": end,
                "trades": len(pnls) - fold_pnl,
                "net_return": final / fold_cash - 1 if fold_cash else None,
            }
        )
        fold_cash, fold_pnl, fold_start = final, len(pnls), end

    books_ok = intraday = True
    for frame in frames:
        ts = frame["ts"]
        if ts - previous != 3600 or ts % 3600:
            raise ValueError("hourly frame gap")
        previous = ts
        rows = frame["bars"]
        books = frame.get("books", {})
        minutes = frame.get("minutes", {})
        if "KRW-BTC" not in rows or held.keys() - rows.keys():
            raise ValueError("missing valuation")
        if ts % 86400 == 0 and len(history["KRW-BTC"]) >= 24:
            daily.append(history["KRW-BTC"][-1]["close"])
        if ts < start:
            for m in history.keys() - rows.keys():
                history[m].clear()
            for m, b in rows.items():
                history[m].append(b)
                history[m] = history[m][-25:]
            continue
        if ts == start:
            warmed = len(daily) >= 20
        if ts - fold_start >= 91 * 86400 and len(folds) < 3:
            roll_forward(ts)
        if any(not 0 <= ts - b["timestamp"] / 1000 <= 2 for b in books.values()):
            raise ValueError("future or stale orderbook")
        if any(m not in books for m in held):
            books_ok = False

        def bid(m, books=books, rows=rows):
            return (
                books[m]["orderbook_units"][0]["bid_price"]
                if m in books
                else rows[m]["open"]
            )

        def sell(m, price):
            nonlocal cash
            if held[m]["qty"] * price < 5000:
                held[m]["dust"] = True
                return
            p = held.pop(m)
            net = price * p["qty"] * (1 - slip) * (1 - fee)
            cash += net
            gain = net - p["cost"]
            pnls.append(gain)
            returns.append(gain / p["cost"])
            risk["losses"] = risk.get("losses", 0) + 1 if gain < 0 else 0

        def sample(t, e):
            nonlocal stopped
            points.append((t, e))
            reason = mark(risk, t, e)
            if reason == "MDD" or not stopped:
                stopped = reason

        sample(ts, cash + sum(p["qty"] * bid(m) for m, p in held.items()))
        exited = set()
        for m, p in list(held.items()):
            if (
                p.get("dust")
                or stopped == "MDD"
                or exit_reason(p, bid(m), ts, frame.get("change5", {}).get(m))
            ):
                sell(m, bid(m))
                exited.add(m)
        btc = history["KRW-BTC"]
        changes = frame.get("change5", {})
        if "KRW-BTC" not in changes:
            intraday = False
        reg = regime(daily, changes.get("KRW-BTC", 0))
        eligible = frame.get("eligible", rows)
        if "eligible" not in frame:
            intraday = False
        amounts = {
            m: sum(b["value"] for b in h[-24:])
            for m, h in history.items()
            if len(h) >= 25 and m in rows and m in eligible
        }
        ranked = []
        for m in universe(amounts):
            if m not in books:
                books_ok = False
            if m not in changes:
                intraday = False
            f = features(history[m], btc)
            if not reject(f, reg) and m not in held and m not in exited:
                ranked.append((-f["rs"], m, f["atr_pct"] * history[m][-1]["close"]))
        for _, m, atr in sorted(ranked):
            if stopped or risk.get("losses", 0) >= 5:
                break
            exposure = sum(p["qty"] * bid(k) for k, p in held.items())
            price = (
                books[m]["orderbook_units"][0]["ask_price"]
                if m in books
                else rows[m]["open"]
            ) * (1 + slip)
            amt = size(
                cash + exposure,
                exposure,
                cash,
                cap,
                atr,
                price,
                len(held),
                2 * (fee + slip),
                fee,
            )
            if not amt or m in books and not quality(books[m], ts, amt):
                continue
            cash -= amt * (1 + fee)
            held[m] = {
                "opened": ts,
                "entry_price": price,
                "qty": amt / price,
                "cost": amt * (1 + fee),
                "atr": atr,
                "stop": price - 2 * atr,
                "high": price,
            }
        for m in held:
            if len(minutes.get(m, [])) != 60:
                intraday = False
            elif any(b.get("ts") != ts + j * 60 for j, b in enumerate(minutes[m])):
                raise ValueError("minute gap")
        # Evaluate active barriers before using this hour's high.
        for i in (
            range(60)
            if held and all(len(minutes.get(m, [])) == 60 for m in held)
            else [None]
        ):
            t = ts + (i + 1) * 60 - 1 if i is not None else ts + 3599
            step = {m: (minutes[m][i] if i is not None else rows[m]) for m in held}
            for m, p in list(held.items()):
                b = step[m]
                if i is not None and "change5" not in b:
                    intraday = False
                if "bid" not in b:
                    books_ok = False
                if (
                    min(b["low"], b.get("bid", b["low"])) <= p["stop"]
                    or b.get("change5", 0) <= -0.05
                    or stopped == "MDD"
                ):
                    sell(m, b["low"])
            if any("bid" not in step[m] for m in held):
                books_ok = False
            sample(
                t,
                cash
                + sum(
                    p["qty"] * step[m].get("bid", step[m]["close"])
                    for m, p in held.items()
                ),
            )
        for m, p in held.items():
            trail(p, rows[m]["high"], fee, slip)
        for m in history.keys() - rows.keys():
            history[m].clear()
        for m, b in rows.items():
            history[m].append(b)
            history[m] = history[m][-25:]
        if not books:
            books_ok = False
    roll_forward(previous + 3600)
    elapsed = (previous + 3600 - start) // 86400
    return dict(
        **metrics(points, pnls),
        days=elapsed,
        quarters=sum(f["end"] - f["start"] >= 91 * 86400 for f in folds),
        folds=folds,
        warmed=warmed,
        orderbooks=books_ok,
        intraday=intraday,
        expectancy_bp=sum(returns) * 10000 / len(returns) if returns else None,
        strategy_version="stage-a-1",
        halt=stopped,
        open_positions=len(held),
    )


def backtest(frames, cash=1000000, cap=100000, warmup=0):
    result = run(frames, cash, cap, warmup=warmup)
    stress = run(frames, cash, cap, 2, warmup)
    result["stress_return"] = stress["net_return"]
    for field in ("orderbooks", "intraday"):
        result[field] = result[field] and stress[field]
    result["gate"] = (
        "HOLD_MISSING_ORDERBOOK"
        if not result["orderbooks"]
        else "HOLD_MISSING_INTRADAY"
        if not result["intraday"]
        else "PASS"
        if passes(result, "oos")
        else "FAIL"
    )
    return result


def from_file(path, days):
    frames = json.loads(path.read_text())
    if not frames or days < 1:
        raise ValueError("empty replay")
    return backtest(frames, warmup=max(0, len(frames) - days * 24))
