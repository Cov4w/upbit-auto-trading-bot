from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))


def size(equity, exposure, cash, cap, atr, price, count, cost=0.003, fee=0.0005):
    if count >= 3 or atr <= 0 or price <= 0:
        return 0
    amount = int(
        min(
            0.005 * equity / (2 * atr / price + cost),
            0.2 * equity,
            0.6 * equity - exposure,
            cash / (1 + fee),
            cap,
        )
    )
    return amount if amount >= 6000 else 0


def mark(state, ts, equity, flow=0):
    if equity < 0:
        raise ValueError("invalid equity")
    day = datetime.fromtimestamp(ts, KST).date().isoformat()
    if not state:
        state.update(day=day, day_start=1, peak=1, index=1, last=equity)
    if day != state["day"]:
        state.update(day=day, day_start=state["index"])
    if state["last"] > 0:
        state["index"] *= (equity - flow) / state["last"]
    state.update(last=equity, peak=max(state["peak"], state["index"]))
    if state["index"] <= 0.9 * state["peak"]:
        return "MDD"
    if state["index"] <= 0.97 * state["day_start"]:
        return "DAILY"
    if state.get("losses", 0) >= 5:
        return "STREAK"


def halt(repo, db, reason, ts):
    if (
        not repo.get(db, "halt")
        or reason == "MDD"
        and repo.get(db, "halt")["reason"] != "MDD"
    ):
        repo.put(db, "halt", {"reason": reason, "ts": ts})
    repo.put(db, "running", False)
