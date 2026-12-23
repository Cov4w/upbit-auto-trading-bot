import re

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request

from backend.core.backtest.engine import from_file
from backend.models.schemas import (
    BotStatus,
    StartBotRequest,
    TickerToggleRequest,
    UpdateConfigRequest,
)

from .auth import require_admin

router = APIRouter(dependencies=[Depends(require_admin)])


def service(request: Request):
    return request.app.state.trading_bot


bot_service = Depends(service)


def ok(message, data=None):
    return {"success": True, "message": message, "data": data}


@router.get("/status", response_model=BotStatus)
def status(bot=bot_service):
    return bot.get_status()


def check(t):
    if not re.fullmatch("[A-Z0-9]{1,20}", t):
        raise HTTPException(422, "Ticker required")
    return t


@router.post("/start")
def start(request: StartBotRequest | None = None, bot=bot_service):
    try:
        with bot.control:
            if bot.worker and bot.worker.is_alive():
                raise RuntimeError("Already active")
            if request and request.tickers is not None:
                bot.tickers = [check(t) for t in request.tickers]
            bot.start()
    except RuntimeError as e:
        raise HTTPException(409, str(e))
    return ok("Started", bot.get_status())


@router.post("/stop")
def stop(bot=bot_service):
    bot.stop()
    return ok(bot.state, bot.get_status())


@router.post("/halt/reset")
def reset(bot=bot_service):
    try:
        bot.clear_halt()
    except RuntimeError as e:
        raise HTTPException(409, str(e))
    return ok("Halt cleared")


@router.post("/retrain")
def retrain():
    raise HTTPException(409, "Stage A disables ML")


@router.post("/config")
def config(request: UpdateConfigRequest, bot=bot_service):
    if request.model_fields_set - {"trade_amount"}:
        raise HTTPException(409, "Frozen Stage A parameters")
    if not request.trade_amount or request.trade_amount < 6000:
        raise HTTPException(422, "Minimum 6000 KRW")
    with bot.control, bot.repo.tx() as db:
        bot.repo.put(db, "cap", int(request.trade_amount))
        bot.cap = int(request.trade_amount)
    return ok("Updated", {"updated": {"trade_amount": bot.cap}})


@router.post("/ticker/toggle")
def toggle(request: TickerToggleRequest, bot=bot_service):
    t = check(request.ticker)
    with bot.control:
        active = t not in bot.tickers
        bot.tickers = (
            bot.tickers + [t] if active else [v for v in bot.tickers if v != t]
        )
    return ok(
        "Updated", {"ticker": t, "is_active": active, "active_tickers": bot.tickers}
    )


@router.post("/update-recommendations")
def refresh(bot=bot_service):
    if bot.state != "RUNNING":
        raise HTTPException(409, "Start paper monitor first")
    bot.refresh.set()
    return ok("Queued")


@router.post("/backtest/run")
def run(
    tasks: BackgroundTasks,
    days: int = Query(365, ge=1),
    async_mode: bool = True,
    bot=bot_service,
):
    path = bot.repo.path.with_name("replay.json")
    if not path.exists():
        raise HTTPException(409, "Missing replay.json")

    def work():
        try:
            bot.result = {"status": "done", "results": from_file(path, days)}
        except (ValueError, KeyError, TypeError, IndexError, OSError, ArithmeticError):
            bot.result = {"status": "failed", "message": "Invalid replay"}

    with bot.control:
        if bot.result.get("status") == "running":
            raise HTTPException(409, "Running")
        bot.result = {"status": "running"}
    if async_mode:
        tasks.add_task(work)
    else:
        work()
    return ok("Replay", bot.result)


@router.get("/backtest/status")
def progress(bot=bot_service):
    return ok("Replay", bot.result)
