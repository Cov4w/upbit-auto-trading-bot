import json
import sqlite3
import time
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_migrations(version INTEGER PRIMARY KEY);
INSERT OR IGNORE INTO schema_migrations VALUES(1);
CREATE TABLE IF NOT EXISTS import_map(source TEXT,old_id INTEGER,new_id INTEGER,PRIMARY KEY(source,old_id));
CREATE TABLE IF NOT EXISTS bot_state(scope TEXT,k TEXT,value TEXT,PRIMARY KEY(scope,k));
CREATE TABLE IF NOT EXISTS orders(
 identifier TEXT PRIMARY KEY,scope TEXT NOT NULL,market TEXT NOT NULL,signal_bar INTEGER NOT NULL,
 side TEXT NOT NULL,intent TEXT NOT NULL,amount TEXT,atr TEXT,state TEXT,created REAL,
 reference_price TEXT,dispatch_attempted_at REAL,uuid TEXT UNIQUE,paid_fee TEXT DEFAULT '0',qty TEXT DEFAULT '0',funds TEXT DEFAULT '0',
 UNIQUE(scope,market,signal_bar,side,intent));
CREATE UNIQUE INDEX IF NOT EXISTS active_order ON orders(scope,market)
 WHERE state IN ('PENDING','SUBMITTED','PARTIAL','UNKNOWN');
CREATE TABLE IF NOT EXISTS fills(order_uuid TEXT,trade_uuid TEXT,volume TEXT,funds TEXT,
 PRIMARY KEY(order_uuid,trade_uuid),FOREIGN KEY(order_uuid) REFERENCES orders(uuid));
CREATE TABLE IF NOT EXISTS bot_positions(scope TEXT,market TEXT,payload TEXT,PRIMARY KEY(scope,market));
CREATE TABLE IF NOT EXISTS trades(id INTEGER PRIMARY KEY,scope TEXT,ticker TEXT,timestamp TEXT,entry_price TEXT,
 exit_price TEXT,profit_rate REAL,is_profitable INTEGER,model_confidence REAL,status TEXT,pnl TEXT,raw TEXT);
CREATE TABLE IF NOT EXISTS equity_snapshots(scope TEXT,ts REAL,equity TEXT,twr REAL);
CREATE TABLE IF NOT EXISTS candidate_signals(scope TEXT,ts REAL,market TEXT,payload TEXT);
CREATE TABLE IF NOT EXISTS orderbook_snapshots(scope TEXT,ts REAL,market TEXT,payload TEXT);
CREATE TABLE IF NOT EXISTS candles(market TEXT,unit TEXT,ts INTEGER,received REAL,payload TEXT,PRIMARY KEY(market,unit,ts));
CREATE INDEX IF NOT EXISTS equity_time ON equity_snapshots(scope,ts);
"""
ACTIVE = "state IN ('PENDING','SUBMITTED','PARTIAL','UNKNOWN')"


def encode(value):
    return json.dumps(value, default=str, allow_nan=False)


class Repository:
    def __init__(self, path, scope="paper", cash=1000000):
        self.path = Path(path).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.scope = scope
        with self.tx() as db:
            cols = {r[1] for r in db.execute("pragma table_info(trades)")}
            if cols and "scope" not in cols:
                raise RuntimeError("Run backend.core.data.migrate offline")
            if (
                cols
                and db.execute("SELECT max(version) FROM schema_migrations").fetchone()[
                    0
                ]
                != 1
            ):
                raise ValueError("unknown schema")
            db.executescript("BEGIN IMMEDIATE;" + SCHEMA)
            db.execute(
                "INSERT OR IGNORE INTO bot_state VALUES(?,?,?)",
                (scope, "cash", encode(str(cash))),
            )

    @contextmanager
    def tx(self, write=True):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                yield db
        finally:
            db.close()

    def get(self, db, key, default=None):
        row = db.execute(
            "SELECT value FROM bot_state WHERE scope=? AND k=?", (self.scope, key)
        ).fetchone()
        return json.loads(row[0]) if row else default

    def put(self, db, key, value):
        db.execute(
            "INSERT OR REPLACE INTO bot_state VALUES(?,?,?)",
            (self.scope, key, encode(value)),
        )

    def positions(self, db):
        return {
            r[0]: json.loads(r[1])
            for r in db.execute(
                "SELECT market,payload FROM bot_positions WHERE scope=?", (self.scope,)
            )
        }

    def save(self, db, m, p):
        db.execute(
            "INSERT OR REPLACE INTO bot_positions VALUES(?,?,?)",
            (self.scope, m, encode(p)),
        )

    def active(self, db):
        return [
            dict(r)
            for r in db.execute(
                "SELECT * FROM orders WHERE scope=? AND " + ACTIVE, (self.scope,)
            )
        ]

    def snapshot(self):
        with self.tx(False) as db:
            return (
                self.positions(db),
                self.active(db),
                Decimal(self.get(db, "cash")),
                self.get(db, "halt"),
            )

    def record(self, table, market, payload):
        if table not in ("orderbook_snapshots", "candidate_signals"):
            raise ValueError(table)
        with self.tx() as db:
            db.execute(
                f"INSERT INTO {table} VALUES(?,?,?,?)",
                (self.scope, time.time(), market, encode(payload)),
            )
