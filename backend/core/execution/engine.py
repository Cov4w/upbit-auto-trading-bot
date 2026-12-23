import logging
import random
import threading
import time
import uuid
from decimal import Decimal as D

from ..data.market_data import iso
from ..exchange.base import Rejected
from ..risk.risk_manager import halt
from ..strategy.selector import quality

log = logging.getLogger(__name__)


def number(v):
    n = D(str(v))
    if not n.is_finite() or n < 0:
        raise ValueError("invalid amount")
    return n


class ExecutionEngine:
    def __init__(self, repo, exchange):
        self.repo = repo
        self.exchange = exchange
        self.retry = {}
        self.lock = threading.RLock()

    def place(self, market, side, amount, bar, book, generation, atr=0):
        r = self.repo
        amount = number(amount)
        buy = side == "bid"
        if side not in ("bid", "ask") or not amount:
            return
        key = str(uuid.uuid4())
        bid = number(book["orderbook_units"][0]["bid_price"])
        if not bid:
            return
        now = time.time()
        if not 0 <= now - book["timestamp"] / 1000 <= 2:
            return
        if buy and (amount < 6000 or atr <= 0 or not quality(book, now, float(amount))):
            return
        with r.tx() as db:
            positions = r.positions(db)
            orders = r.active(db)
            if r.get(db, "generation") != generation or any(
                o["market"] == market for o in orders
            ):
                return
            if buy:
                if not r.get(db, "running") or r.get(db, "halt") or market in positions:
                    return
                if (
                    r.get(db, "exit:" + market) == bar
                    or len(positions) + sum(o["side"] == "bid" for o in orders) >= 3
                ):
                    return
                if orders:
                    return
                cash = D(r.get(db, "cash"))
                if cash < amount * D("1.0005") or amount > D(
                    r.get(db, "cap", str(amount))
                ):
                    return
                intent = "open"
            else:
                p = positions.get(market)
                if not p or p["status"] == "QUARANTINED" or D(p["amount"]) != amount:
                    return
                if amount * bid < 5000:
                    p["status"] = "DUST"
                    p["exit_pending"] = True
                    r.save(db, market, p)
                    return
                intent = "close:" + p["id"] + ":" + str(p.get("attempt", 0))
            reference = book["orderbook_units"][0]["ask_price" if buy else "bid_price"]
            if not db.execute(
                """INSERT OR IGNORE INTO orders(identifier,scope,market,signal_bar,side,intent,amount,atr,state,created,reference_price)
                VALUES(?,?,?,?,?,?,?,?,'PENDING',?,?)""",
                (
                    key,
                    r.scope,
                    market,
                    bar,
                    side,
                    intent,
                    str(amount),
                    str(atr),
                    now,
                    str(reference),
                ),
            ).rowcount:
                return
        with self.lock:
            with r.tx() as db:
                if (
                    r.get(db, "generation") != generation
                    or (
                        buy
                        and (
                            not r.get(db, "running")
                            or r.get(db, "halt")
                            or amount > D(r.get(db, "cap", str(amount)))
                        )
                    )
                    or time.time() - book["timestamp"] / 1000 > 2
                ):
                    db.execute(
                        "UPDATE orders SET state='CANCELED' WHERE identifier=?", (key,)
                    )
                    if not buy:
                        pos = r.positions(db)[market]
                        pos["attempt"] = pos.get("attempt", 0) + 1
                        r.save(db, market, pos)
                    return
                if not db.execute(
                    "UPDATE orders SET dispatch_attempted_at=? WHERE identifier=? AND state='PENDING' AND dispatch_attempted_at IS NULL",
                    (time.time(), key),
                ).rowcount:
                    return
            try:
                result = self.exchange.submit(market, side, amount, key)
                if "trades" not in result:
                    with r.tx() as db:
                        db.execute(
                            "UPDATE orders SET uuid=?,state='SUBMITTED' WHERE identifier=?",
                            (result["uuid"], key),
                        )
                    result = self.exchange.lookup(key)
                self.apply(key, result)
            except Rejected:
                with r.tx() as db:
                    db.execute(
                        "UPDATE orders SET state='REJECTED' WHERE identifier=?", (key,)
                    )
                    if not buy:
                        halt(r, db, "EXIT_REJECTED", time.time())
            except Exception:
                log.exception("Submission outcome uncertain")
                self.unknown(key)
        return key

    def unknown(self, key):
        with self.repo.tx() as db:
            db.execute(
                "UPDATE orders SET state='UNKNOWN' WHERE identifier=? AND state NOT IN ('FILLED','CANCELED','REJECTED')",
                (key,),
            )
        log.warning("Order requires reconciliation %s", key)

    def reconcile(self, cancel_buys=False):
        with self.lock:
            for o in self.repo.snapshot()[1]:
                key = o["identifier"]
                if o["state"] == "PENDING" and o["dispatch_attempted_at"] is None:
                    with self.repo.tx() as db:
                        db.execute(
                            "UPDATE orders SET state='CANCELED' WHERE identifier=? AND dispatch_attempted_at IS NULL",
                            (key,),
                        )
                    continue
                now = time.time()
                overdue = now - o["created"] >= 60
                if overdue:
                    with self.repo.tx() as db:
                        if not self.repo.get(db, "halt"):
                            halt(self.repo, db, "UNRESOLVED", now)
                            log.error("Unresolved order %s", key)
                due, count = self.retry.get(key, (0, 0))
                if due > now:
                    continue
                try:
                    res = self.exchange.lookup(key)
                    self.apply(key, res)
                    if (
                        cancel_buys
                        and o["side"] == "bid"
                        and res["state"] in ("wait", "watch")
                    ):
                        self.exchange.cancel(key)
                        self.apply(key, self.exchange.lookup(key))
                    if overdue and res["state"] in ("wait", "watch"):
                        self.retry[key] = (now + 30, count)
                    else:
                        self.retry.pop(key, None)
                except Exception:
                    log.exception("Reconciliation deferred")
                    self.unknown(key)
                    self.retry[key] = (
                        now
                        + (30 if overdue else min(8, 2 ** min(4, count)))
                        + random.random(),
                        count + 1,
                    )

    def apply(self, key, data):
        r = self.repo
        with r.tx() as db:
            o = db.execute(
                "SELECT * FROM orders WHERE identifier=? AND scope=?", (key, r.scope)
            ).fetchone()
            if not o or o["state"] in ("FILLED", "CANCELED", "REJECTED"):
                return
            m = o["market"]
            uid = data["uuid"]
            if (
                not uid
                or data.get("identifier", key) != key
                or data["market"] != m
                or data["side"] != o["side"]
                or o["uuid"] not in (None, uid)
            ):
                raise ValueError("mismatched order")
            db.execute("UPDATE orders SET uuid=? WHERE identifier=?", (uid, key))
            for t in data["trades"]:
                v = number(t["volume"])
                f = (
                    number(t["funds"])
                    if t.get("funds") is not None
                    else number(t["price"]) * v
                )
                if not v or not f or not t["uuid"]:
                    raise ValueError("invalid fill")
                prior = db.execute(
                    "SELECT volume,funds FROM fills WHERE order_uuid=? AND trade_uuid=?",
                    (uid, t["uuid"]),
                ).fetchone()
                if prior and (D(prior[0]), D(prior[1])) != (v, f):
                    raise ValueError("changed fill")
                db.execute(
                    "INSERT OR IGNORE INTO fills VALUES(?,?,?,?)",
                    (uid, t["uuid"], str(v), str(f)),
                )
            fills = db.execute(
                "SELECT volume,funds FROM fills WHERE order_uuid=?", (uid,)
            ).fetchall()
            qty = sum((D(t[0]) for t in fills), D(0))
            funds = sum((D(t[1]) for t in fills), D(0))
            fee = number(data["paid_fee"])
            dq, df, dc = (
                qty - D(o["qty"]),
                funds - D(o["funds"]),
                fee - D(o["paid_fee"]),
            )
            if qty != number(data["executed_volume"]) or min(dq, df, dc) < 0:
                raise ValueError("inconsistent totals")
            state = {
                "cancel": "CANCELED",
                "done": "FILLED",
                "wait": "PARTIAL" if qty else "SUBMITTED",
                "watch": "SUBMITTED",
            }[data["state"]]
            if o["side"] == "bid" and funds > D(o["amount"]) + D(".00000001"):
                raise ValueError("excess spend")
            if o["side"] == "ask" and qty > D(o["amount"]):
                raise ValueError("excess volume")
            if state == "FILLED" and not qty:
                raise ValueError("empty fill")
            p = r.positions(db).get(m)
            cash = D(r.get(db, "cash"))
            now = time.time()
            if o["side"] == "bid" and qty:
                price = float(funds / qty)
                if not p:
                    opened = o["dispatch_attempted_at"]
                    timestamps = [
                        t["created_at"] for t in data["trades"] if t.get("created_at")
                    ]
                    if timestamps:
                        from datetime import datetime

                        opened = min(
                            datetime.fromisoformat(t).timestamp() for t in timestamps
                        )
                    p = {
                        "id": key,
                        "opened": opened,
                        "atr": float(o["atr"]),
                        "high": price,
                        "status": "OPEN",
                        "sold": "0",
                        "proceeds": "0",
                    }
                if p["id"] != key:
                    raise ValueError("ownership")
                p.update(
                    amount=str(qty),
                    entry_price=price,
                    cost=str(funds + fee),
                    stop=max(p.get("stop", 0), price - 2 * p["atr"]),
                )
                cash -= df + dc
            elif o["side"] == "ask":
                if not p or dq > D(p["amount"]):
                    raise ValueError("missing position")
                p.update(
                    amount=str(D(p["amount"]) - dq),
                    sold=str(D(p["sold"]) + dq),
                    proceeds=str(D(p["proceeds"]) + df - dc),
                )
                cash += df - dc
                if state in ("FILLED", "CANCELED"):
                    if D(p["amount"]) == 0:
                        cost = D(p["cost"])
                        pnl = D(p["proceeds"]) - cost
                        totals = db.execute(
                            "SELECT funds FROM orders WHERE scope=? AND intent LIKE ?",
                            (r.scope, "close:" + p["id"] + ":%"),
                        ).fetchall()
                        exit_price = (sum(D(row[0]) for row in totals) + df) / D(
                            p["sold"]
                        )
                        db.execute(
                            """INSERT INTO trades(scope,ticker,timestamp,entry_price,exit_price,profit_rate,is_profitable,model_confidence,status,pnl)
                        VALUES(?,?,?,?,?,?,?,0,'closed',?)""",
                            (
                                r.scope,
                                m[4:],
                                iso(now),
                                str(p["entry_price"]),
                                str(exit_price),
                                float(pnl / cost),
                                int(pnl > 0),
                                str(pnl),
                            ),
                        )
                        db.execute(
                            "DELETE FROM bot_positions WHERE scope=? AND market=?",
                            (r.scope, m),
                        )
                        r.put(db, "exit:" + m, int(now) // 3600)
                        losses = r.get(db, "losses", 0) + 1 if pnl < 0 else 0
                        r.put(db, "losses", losses)
                        if losses >= 5:
                            halt(r, db, "STREAK", now)
                        p = None
                    else:
                        p["attempt"] = p.get("attempt", 0) + 1
                        p["exit_pending"] = True
                        if not qty:
                            p["status"] = "QUARANTINED"
                            halt(r, db, "EMPTY_EXIT", now)
            if p:
                r.save(db, m, p)
            r.put(db, "cash", str(cash))
            db.execute(
                "UPDATE orders SET state=?,qty=?,funds=?,paid_fee=? WHERE identifier=?",
                (state, str(qty), str(funds), str(fee), key),
            )
