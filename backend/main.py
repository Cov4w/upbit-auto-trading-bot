import sys
from contextlib import asynccontextmanager
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from datetime import UTC, datetime

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from backend.config import settings
from backend.core.trading_bot import TradingBot
from backend.routers import auth, bot, capital, data, websocket


@asynccontextmanager
async def lifespan(app):
    service = TradingBot()
    app.state.trading_bot = service
    positions, orders, _, _ = service.repo.snapshot()
    if positions or orders:
        service.start(manage=True)
    try:
        yield
    finally:
        service.stop(shutdown=True)
        service.exchange.client.close()


app = FastAPI(lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins.split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)
for module, prefix in [
    (auth, "/api/auth"),
    (bot, "/api/bot"),
    (capital, "/api/capital"),
    (data, "/api/data"),
    (websocket, "/ws"),
]:
    app.include_router(module.router, prefix=prefix)


@app.get("/")
def index():
    return {"success": True, "message": "Trading Bot API", "data": {"docs": "/docs"}}


@app.get("/api/health")
def health(request: Request):
    return {
        "status": "healthy",
        "bot_running": request.app.state.trading_bot.state == "RUNNING",
        "model_loaded": False,
        "timestamp": datetime.now(UTC).isoformat(),
    }
