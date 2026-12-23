import math
import statistics
from datetime import datetime

from ..risk.risk_manager import KST, mark


def metrics(points, pnls):
    state = {}
    daily = {}
    mdd = 0
    for ts, equity, *flow in points:
        mark(state, ts, equity, flow[0] if flow else 0)
        mdd = max(mdd, 1 - state["index"] / state["peak"])
        daily[datetime.fromtimestamp(ts, KST).date()] = state["index"]
    returns = []
    last = 1
    prev = None
    for day, index in sorted(daily.items()):
        if prev:
            returns.extend([0] * ((day - prev).days - 1))
        returns.append(index / last - 1 if last else 0)
        last = index
        prev = day
    sd = statistics.stdev(returns) if len(returns) > 1 else 0
    loss = -sum(x for x in pnls if x < 0)
    return {
        "trades": len(pnls),
        "net_return": last - 1,
        "mdd": mdd,
        "sharpe": math.sqrt(365) * statistics.mean(returns) / sd if sd else None,
        "pf": sum(x for x in pnls if x > 0) / loss if loss else None,
        "expectancy": statistics.mean(pnls) if pnls else None,
    }
