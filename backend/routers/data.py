from fastapi import APIRouter, Depends, HTTPException, Query

from backend.core.data.market_data import STEP, candles, iso
from backend.models.schemas import (
    AccountBalance,
    OHLCVData,
    RecommendationsResponse,
    TradeHistoryResponse,
)

from .auth import require_admin
from .bot import bot_service, check

router = APIRouter(dependencies=[Depends(require_admin)])


@router.get("/balance", response_model=AccountBalance)
def balance(bot=bot_service):
    return bot.balance()


@router.get("/positions")
def positions(bot=bot_service):
    rows = bot.positions()
    return {"success": True, "data": {"positions": rows, "total_positions": len(rows)}}


@router.get("/history", response_model=TradeHistoryResponse)
def history(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=500),
    status: str | None = None,
    bot=bot_service,
):
    with bot.repo.tx(False) as db:
        where = " FROM trades WHERE scope=? AND (? IS NULL OR status=?)"
        args = (bot.repo.scope, status, status)
        total = db.execute("SELECT count(*)" + where, args).fetchone()[0]
        rows = db.execute(
            "SELECT *" + where + " ORDER BY id DESC LIMIT ? OFFSET ?",
            (*args, page_size, (page - 1) * page_size),
        )
        return {
            "trades": [dict(r) for r in rows],
            "total": total,
            "page": page,
            "page_size": page_size,
        }


@router.get("/equity")
def equity(bot=bot_service):
    with bot.repo.tx(False) as db:
        return [
            {"timestamp": iso(ts), "equity": float(e), "twr": twr}
            for ts, e, twr in db.execute(
                "SELECT ts,equity,twr FROM equity_snapshots WHERE scope=? ORDER BY ts DESC LIMIT 1000",
                (bot.repo.scope,),
            )
        ][::-1]


@router.get("/statistics")
def stats(bot=bot_service):
    s = bot.get_status()
    with bot.repo.tx(False) as db:
        high, low = db.execute(
            "SELECT max(profit_rate),min(profit_rate) FROM trades WHERE scope=? AND status='closed'",
            (bot.repo.scope,),
        ).fetchone()
    values = {k: s[k] for k in ("win_rate", "total_trades", "avg_profit_pct")}
    values.update(max_profit_pct=100 * (high or 0), max_loss_pct=100 * (low or 0))
    return {"success": True, "data": values}


@router.get("/recommendations", response_model=RecommendationsResponse)
def recommendations(bot=bot_service):
    return {"recommendations": bot.recs, "updated_at": iso(bot.last_scan)}


@router.get("/ohlcv/{ticker}", response_model=OHLCVData)
def bars(ticker: str, interval: str = "day", bot=bot_service):
    if interval not in STEP:
        raise HTTPException(422, "Unsupported interval")
    rows = candles(bot.repo, bot.exchange, "KRW-" + check(ticker), interval, 200)
    if not rows:
        raise HTTPException(404, "No candles")
    return {
        "ticker": ticker,
        "interval": interval,
        "data": [dict(**b, timestamp=iso(b["ts"])) for b in rows],
    }


@router.get("/paper-report")
def report(replay_expectancy_bp: float = Query(allow_inf_nan=False), bot=bot_service):
    from backend.core.backtest.gates import paper_report

    if bot.live:
        raise HTTPException(409, "Paper only")
    return paper_report(bot.repo, bot.cfg.strategy_version, replay_expectancy_bp)
