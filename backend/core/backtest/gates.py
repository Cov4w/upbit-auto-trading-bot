import json
import math


def passes(report, kind):
    def n(key):
        v = report[key]
        if type(v) not in (float, int) or not math.isfinite(v):
            raise ValueError(key)
        return v

    try:
        if not (n("pf") >= 1.2 and n("expectancy") > 0 and 0 <= n("mdd") < 0.15):
            return False
        if kind == "paper":
            return (
                n("days") >= 60
                and n("trades") >= 100
                and n("degradation_bp") <= 10
                and 0 <= n("cost_bp") <= 10
                and n("duplicates") == n("unresolved") == 0
            )
        return (
            kind == "oos"
            and report["warmed"] is True
            and report["orderbooks"] is True
            and report["intraday"] is True
            and n("days") >= 365
            and n("quarters") >= 4
            and n("trades") >= 200
            and n("net_return") > 0
            and n("sharpe") > 1
            and n("stress_return") > 0
        )
    except (ValueError, KeyError, TypeError):
        return False


def authorize(cfg):
    if cfg.trading_mode == "paper":
        return
    if not (
        cfg.upbit_access_key.get_secret_value().strip()
        and cfg.upbit_secret_key.get_secret_value().strip()
        and cfg.live_approval == cfg.strategy_version
        and cfg.gate_report
    ):
        raise RuntimeError("live locked")
    evidence = json.loads(cfg.gate_report.read_text())
    for kind in ("paper", "oos"):
        report = evidence.get(kind, {})
        if report.get("strategy_version") != cfg.strategy_version or not passes(
            report, kind
        ):
            raise RuntimeError("promotion gate failed")


def paper_report(repo, version, replay_expectancy_bp):
    """Compare paper round trips with a same-window replay in basis points."""
    from .metrics import metrics

    with repo.tx(False) as db:
        if ":paper:" not in repo.scope or not repo.scope.endswith(":" + version):
            raise ValueError("paper scope required")
        points = db.execute(
            "SELECT ts,twr FROM equity_snapshots WHERE scope=? ORDER BY ts",
            (repo.scope,),
        )
        span = db.execute(
            "SELECT max(ts)-min(ts) FROM equity_snapshots WHERE scope=?", (repo.scope,)
        ).fetchone()[0]
        trades = list(
            db.execute(
                "SELECT pnl,profit_rate FROM trades WHERE scope=? AND status='closed'",
                (repo.scope,),
            )
        )
        orders = list(
            db.execute(
                "SELECT side,reference_price,qty,funds FROM orders WHERE scope=? AND CAST(qty AS REAL)>0",
                (repo.scope,),
            )
        )
        costs = []
        for side, reference, qty, funds in orders:
            if not reference:
                break
            ref = float(reference)
            costs.append(
                round(
                    (float(funds) / float(qty) / ref - 1)
                    * 10000
                    * (1 if side == "bid" else -1),
                    8,
                )
            )
        report = metrics(points, [float(t[0]) for t in trades])
        report.update(
            days=(span or 0) / 86400,
            strategy_version=version,
            degradation_bp=replay_expectancy_bp
            - 10000 * sum(t[1] for t in trades) / len(trades)
            if trades
            else None,
            cost_bp=sum(costs) / len(costs)
            if costs and len(costs) == len(orders)
            else None,
            unresolved=len(repo.active(db)),
            duplicates=db.execute(
                """SELECT count(*) FROM (
            SELECT market,signal_bar FROM orders WHERE scope=? AND side='bid' GROUP BY market,signal_bar HAVING count(*)>1)""",
                (repo.scope,),
            ).fetchone()[0],
        )
        report["gate"] = "PASS" if passes(report, "paper") else "FAIL"
        return report
