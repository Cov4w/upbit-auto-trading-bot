import fcntl
import hashlib
import logging
import threading
import time
import uuid
from decimal import Decimal as D

from backend.config import settings

from .backtest.gates import authorize
from .capital_manager import CapitalManager
from .data.features import features
from .data.market_data import confirmed, iso
from .data.repository import Repository
from .exchange.paper import PaperExchange
from .exchange.upbit import UpbitExchange
from .execution.engine import ExecutionEngine
from .risk.risk_manager import halt, mark, size
from .strategy.regime import regime
from .strategy.selector import quality, universe
from .strategy.signals import exit_reason, reject, trail

log = logging.getLogger(__name__)


class TradingBot:
    def __init__(self, cfg=settings, exchange=None):
        authorize(cfg)
        self.cfg = cfg
        self.live = cfg.trading_mode == "live"
        access = cfg.upbit_access_key.get_secret_value()
        account = (
            hashlib.sha256(access.encode()).hexdigest() if self.live else "sandbox"
        )
        self.repo = Repository(
            cfg.trade_db_path,
            f"{account}:{cfg.trading_mode}:{cfg.strategy_version}",
            cfg.initial_cash,
        )
        self.exchange = exchange or (
            UpbitExchange(access, cfg.upbit_secret_key.get_secret_value())
            if self.live
            else PaperExchange(self.repo)
        )
        self.engine = ExecutionEngine(self.repo, self.exchange)
        self.capital = CapitalManager(
            db_path=str(self.repo.path.with_name("capital.db"))
        )
        self.control = threading.RLock()
        self.event = threading.Event()
        self.worker = None
        self.file = None
        self.state = "STOPPED"
        self.tickers = []
        self.regime = "UNKNOWN"
        self.recs = []
        self.prices = {}
        self.api_ok = not self.live
        with self.repo.tx(False) as db:
            self.cap = self.repo.get(db, "cap", cfg.trade_amount)
            self.initial = self.repo.get(db, "initial", cfg.initial_cash)
            self.session_start = db.execute(
                "SELECT coalesce(max(id),0) FROM trades WHERE scope=?",
                (self.repo.scope,),
            ).fetchone()[0]
        with self.repo.tx() as db:
            self.repo.put(db, "initial", self.initial)
        self.last_bar = None
        self.markets = []
        self.result = {}
        self.refresh = threading.Event()
        self.last_minute = {}
        self.last_scan = 0
        self.scan_thread = None
        self.pending_scan = None

    def start(self, manage=False):
        with self.control:
            if self.worker and self.worker.is_alive():
                raise RuntimeError("Already active")
            authorize(self.cfg)
            self.file = self.repo.path.with_suffix(".lock").open("a")
            try:
                fcntl.flock(self.file, fcntl.LOCK_EX | fcntl.LOCK_NB)
                if self.live:
                    self.exchange.balances()
                self.generation = uuid.uuid4().hex
                with self.repo.tx() as db:
                    if self.repo.get(db, "halt") and not manage:
                        raise RuntimeError("Halted")
                    self.repo.put(db, "generation", self.generation)
                    self.repo.put(db, "running", not manage)
                self.pending_scan = None
                self.state = "MANAGE_ONLY" if manage else "RUNNING"
                self.event = threading.Event()
                self.worker = threading.Thread(target=self.loop, daemon=True)
                self.worker.start()
            except Exception as exc:
                self.file.close()
                raise RuntimeError("Start blocked") from exc

    def stop(self, shutdown=False):
        with self.control, self.engine.lock:
            if not self.worker or not self.worker.is_alive():
                return
            with self.repo.tx() as db:
                self.repo.put(db, "running", False)
                busy = self.repo.positions(db) or self.repo.active(db)
            self.state = "MANAGE_ONLY" if busy else "STOPPING"
            if shutdown or not busy:
                self.event.set()
        if self.event.is_set() and self.worker != threading.current_thread():
            self.worker.join(10)

    def loop(self):
        try:
            while not self.event.is_set():
                try:
                    self.tick()
                except Exception:
                    self.api_ok = False
                    log.exception("Cycle failed, entries suspended")
                self.event.wait(1)
        finally:
            if self.scan_thread:
                self.scan_thread.join()
            self.state = "STOPPED"
            self.file.close()

    def synchronize(self):
        positions, orders, cash, _ = self.repo.snapshot()
        if not self.live:
            return True
        balances = self.exchange.balances()
        self.balances = balances
        ok = True
        for m, p in positions.items():
            if any(o["market"] == m for o in orders):
                continue
            free, locked = map(D, balances.get(m[4:], ("0", "0")))
            if free != D(p["amount"]) or locked or p["status"] == "QUARANTINED":
                ok = False
                with self.repo.tx() as db:
                    p["status"] = "QUARANTINED"
                    self.repo.save(db, m, p)
        return ok and D(balances.get("KRW", ("0",))[0]) >= cash

    def clear_halt(self):
        with self.control, self.engine.lock:
            if self.worker and self.worker.is_alive():
                raise RuntimeError("Stop after reconciliation")
            if self.repo.snapshot()[1] or not self.synchronize():
                raise RuntimeError("Unreconciled")
            with self.repo.tx() as db:
                self.repo.put(db, "previous_halt", self.repo.get(db, "halt"))
                self.repo.put(db, "halt", None)
                self.repo.put(db, "losses", 0)
                risk = self.repo.get(db, "risk")
                if risk:
                    risk.update(day_start=risk["index"], peak=risk["index"])
                    self.repo.put(db, "risk", risk)

    def books(self, markets):
        books = self.exchange.books(list(markets))
        if any(
            m not in books or not 0 <= time.time() - books[m]["timestamp"] / 1000 <= 2
            for m in markets
        ):
            books = self.exchange.books(list(markets))
        for m, b in books.items():
            self.repo.record("orderbook_snapshots", m, b)
            if not 0 <= time.time() - b["timestamp"] / 1000 <= 2:
                raise ValueError("stale")
            price = b["orderbook_units"][0]["bid_price"]
            if price <= 0:
                raise ValueError("price")
            self.prices[m] = price
        if set(markets) - books.keys():
            raise ValueError("missing book")
        if not self.live:
            self.exchange.quotes = books
        return books

    def change(self, m):
        minute = int(time.time()) // 60
        if self.last_minute.get(m, (0,))[0] != minute:
            bars = confirmed(self.repo, self.exchange, m, "minute1", 6, minute * 60)
            self.last_minute[m] = (minute, bars[-1]["close"] / bars[0]["close"] - 1)
        return self.last_minute[m][1]

    def tradable(self, m, side, amount):
        if not self.live:
            return True
        row = self.exchange.chance(m)
        if row["market"]["state"] != "active":
            return False
        minimum = D(row["market"][side]["min_total"])
        if D(amount) * (1 if side == "bid" else D(str(self.prices[m]))) < minimum:
            return False
        if side == "bid":
            return (
                D(row["bid_fee"]) <= D(".0005")
                and D(row["bid_account"]["balance"]) >= D(amount) * D("1.0005")
                and not sum(map(D, self.balances.get(m[4:], ("0", "0"))))
                and not D(row["ask_account"]["balance"])
                and not D(row["ask_account"]["locked"])
            )
        return D(row["ask_account"]["balance"]) == D(amount) and not D(
            row["ask_account"]["locked"]
        )

    def tick(self):
        r = self.repo
        self.engine.reconcile(self.state != "RUNNING" or bool(r.snapshot()[3]))
        ok = self.synchronize()
        positions, orders, cash, reason = r.snapshot()
        if reason:
            self.state = "MANAGE_ONLY"
        if self.state != "RUNNING" and not positions and not orders:
            self.event.set()
            return
        now = time.time()
        bar = int(now) // 3600
        protected = {m for m, p in positions.items() if p["status"] != "QUARANTINED"}
        self.books(protected)
        if not orders and not any(
            p["status"] == "QUARANTINED" for p in positions.values()
        ):
            equity = float(cash) + sum(
                float(p["amount"]) * self.prices[m] for m, p in positions.items()
            )
            with r.tx() as db:
                risk = r.get(db, "risk", {})
                reason = mark(risk, now, equity)
                if reason:
                    halt(r, db, reason, now)
                r.put(db, "risk", risk)
                db.execute(
                    "INSERT INTO equity_snapshots VALUES(?,?,?,?)",
                    (r.scope, now, str(equity), risk["index"]),
                )
        reason = r.snapshot()[3]
        if reason:
            self.state = "MANAGE_ONLY"
            if orders:
                self.engine.reconcile(True)
        for m, p in positions.items():
            if p["status"] == "QUARANTINED" or any(o["market"] == m for o in orders):
                continue
            bid = self.prices[m]
            force = reason and reason["reason"] == "MDD"
            trigger = force or p.get("exit_pending") or exit_reason(p, bid, now, None)
            if not trigger:
                try:
                    if p.get("bar") != bar and p["opened"] <= (bar - 1) * 3600:
                        trail(
                            p, confirmed(r, self.exchange, m, "minute60", 1)[0]["high"]
                        )
                        p["bar"] = bar
                        with r.tx() as db:
                            r.save(db, m, p)
                    trigger = exit_reason(p, bid, now, self.change(m))
                except Exception:
                    log.exception("Missing protection data for %s", m)
                    ok = False
                    trigger = exit_reason(p, bid, now, None)
            if trigger and D(p["amount"]) * D(str(bid)) < 5000:
                if p["status"] != "DUST":
                    p.update(status="DUST", exit_pending=True)
                    with r.tx() as db:
                        r.save(db, m, p)
                    log.warning("Below exchange minimum: %s", m)
                continue
            if trigger and self.tradable(m, "ask", p["amount"]):
                self.engine.place(
                    m, "ask", p["amount"], bar, self.books([m])[m], self.generation
                )
        self.api_ok = ok
        if not ok or orders or self.state != "RUNNING":
            return
        if self.scan_thread and self.scan_thread.is_alive():
            return
        if self.pending_scan:
            scan_bar, candidates = self.pending_scan
            self.pending_scan = None
            if scan_bar == bar:
                self.enter(bar, candidates)
                self.last_bar = bar
        elif self.last_bar != bar or self.refresh.is_set():
            self.refresh.clear()
            self.scan_thread = threading.Thread(
                target=self.collect, args=(bar,), daemon=True
            )
            self.scan_thread.start()
        elif self.markets and now - self.last_scan >= 30:
            self.books(self.markets)
            self.last_scan = now

    def collect(self, bar):
        try:
            self.scan(bar)
        except Exception:
            log.exception("No entries: scan unavailable")

    def scan(self, bar):
        r = self.repo
        self.markets = universe(self.exchange.universe())
        btc = confirmed(r, self.exchange, "KRW-BTC", "minute60", 25)
        days = confirmed(r, self.exchange, "KRW-BTC", "day", 20)
        self.regime = regime([d["close"] for d in days], self.change("KRW-BTC"))
        candidates = []
        for m in self.markets:
            if self.event.is_set() or self.state != "RUNNING":
                return
            try:
                rows = confirmed(r, self.exchange, m, "minute60", 25, bar * 3600)
                f = features(rows, btc)
                candidates.append((-f["rs"], m, rows[-1]["close"], f))
            except ValueError:
                r.record("candidate_signals", m, {"reason": "GAP"})
        self.pending_scan = (bar, candidates)

    def enter(self, bar, candidates):
        r = self.repo
        self.regime = regime(
            [d["close"] for d in confirmed(r, self.exchange, "KRW-BTC", "day", 20)],
            self.change("KRW-BTC"),
        )
        books = self.books(self.markets)
        recs = []
        for _, m, price, f in sorted(candidates):
            p, orders, cash, reason = r.snapshot()
            exp = sum(
                float(v["amount"]) * self.prices[k]
                for k, v in p.items()
                if k in self.prices
            )
            a = f["atr_pct"] * price
            money = size(
                float(cash) + exp,
                exp,
                float(cash),
                self.cap,
                a,
                books[m]["orderbook_units"][0]["ask_price"],
                len(p),
            )
            why = reject(f, self.regime)
            if not why and (reason or orders or m in p or not money):
                why = "RISK"
            if not why and self.tickers and m[4:] not in self.tickers:
                why = "FILTER"
            if not why and not quality(books[m], time.time(), money):
                why = "BOOK"
            if not why and (self.last_bar == bar or time.time() - bar * 3600 > 60):
                why = "LATE"
            if not why and not self.tradable(m, "bid", money):
                why = "ACCOUNT"
            if not why and (
                int(time.time()) // 3600 != bar
                or not self.engine.place(
                    m, "bid", money, bar, books[m], self.generation, a
                )
            ):
                why = "BLOCKED"
            r.record("candidate_signals", m, {"features": f, "reason": why, "bar": bar})
            recs.append(
                {
                    "ticker": m[4:],
                    "score": max(0, min(100, 50 + 100 * f["rs"])),
                    "current_price": price,
                    "confidence": 0,
                    "recommendation": not why,
                    "features": f,
                }
            )
        self.recs = recs
        self.last_scan = time.time()

    def positions(self, positions=None):
        result = []
        if positions is None:
            positions = self.repo.snapshot()[0]
        for m, p in positions.items():
            cp = self.prices.get(m)
            profit = cp / p["entry_price"] - 1 if cp else None
            result.append(
                {
                    "ticker": m[4:],
                    "entry_price": p["entry_price"],
                    "amount": float(p["amount"]),
                    "entry_time": iso(p["opened"]),
                    "current_price": cp,
                    "profit_rate": profit,
                    "profit_pct": profit * 100 if profit is not None else None,
                    "status": p["status"],
                }
            )
        return result

    def balance(self):
        positions, orders, cash, _ = self.repo.snapshot()
        holdings = self.positions(positions)
        total = float(cash) + sum(
            p["amount"] * (p["current_price"] or p["entry_price"]) for p in holdings
        )
        reserved = sum(
            max(0, float(o["amount"]) - float(o["funds"])) * 1.0005
            for o in orders
            if o["side"] == "bid"
        )
        initial = self.initial
        return {
            "krw_balance": max(0, float(cash) - reserved),
            "total_value": total,
            "holdings": holdings,
            "initial_balance": initial,
            "profit_amount": total - initial,
            "profit_rate": (total / initial - 1) * 100,
            "api_ok": self.api_ok
            and not orders
            and all(p["current_price"] for p in holdings),
        }

    def get_status(self):
        with self.repo.tx(False) as db:
            n, w, avg = db.execute(
                "SELECT count(*),avg(is_profitable),avg(profit_rate) FROM trades WHERE scope=? AND status='closed'",
                (self.repo.scope,),
            ).fetchone()
            reason = self.repo.get(db, "halt")
            count, rate = db.execute(
                "SELECT count(*),avg(is_profitable) FROM trades WHERE scope=? AND id>? AND status='closed'",
                (self.repo.scope, self.session_start),
            ).fetchone()
        return {
            "is_running": self.state == "RUNNING",
            "lifecycle": self.state,
            "tickers": self.tickers,
            "use_ai_selection": False,
            "recommended_coins": self.recs,
            "positions": {p["ticker"]: p for p in self.positions()},
            "model_accuracy": 0,
            "total_trades": n,
            "win_rate": 100 * (w or 0),
            "avg_profit_pct": 100 * (avg or 0),
            "session_trades": count,
            "session_win_rate": 100 * (rate or 0),
            "last_trained": None,
            "total_learning_samples": 0,
            "is_updating_recommendations": self.refresh.is_set(),
            "trade_amount": self.cap,
            "use_dynamic_sizing": False,
            "use_dynamic_target": False,
            "use_net_profit": True,
            "trading_mode": self.cfg.trading_mode,
            "regime": self.regime,
            "halt_state": reason,
            "strategy_version": self.cfg.strategy_version,
            "model_enabled": False,
            "api_ok": self.api_ok,
        }
