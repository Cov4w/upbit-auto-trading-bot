import asyncio
import time

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect

from backend.config import settings
from backend.core.data.market_data import iso

from .auth import get_current_user, require_admin

router = APIRouter()


@router.websocket("/live")
@router.websocket("/logs")
async def stream(ws: WebSocket):
    if ws.headers.get("origin") not in (None, *settings.origins.split(",")):
        await ws.close(4403)
        return
    await ws.accept()
    try:
        frame = await asyncio.wait_for(ws.receive_json(), 5)
        if (
            not isinstance(frame, dict)
            or frame.get("type") != "auth"
            or not isinstance(frame.get("token"), str)
        ):
            await ws.close(4401)
            return
        bot = ws.app.state.trading_bot
        first = True
        while True:
            require_admin(await get_current_user(frame["token"]))
            if ws.url.path.endswith("/live"):
                status = await asyncio.to_thread(bot.get_status)
                await ws.send_json(
                    {
                        "type": "status" if first else "update",
                        "timestamp": iso(time.time()),
                        "data": status
                        if first
                        else {"status": status, "prices": bot.prices},
                    }
                )
            else:
                await ws.send_json(
                    {
                        "type": "log",
                        "level": "info",
                        "message": bot.state,
                        "timestamp": iso(time.time()),
                    }
                )
            first = False
            try:
                msg = await asyncio.wait_for(ws.receive_text(), 10)
                if "ping" in msg:
                    await ws.send_json({"type": "pong"})
            except TimeoutError:
                pass
    except WebSocketDisconnect:
        return
    except HTTPException as exc:
        await ws.close(4403 if exc.status_code == 403 else 4401)
    except (TimeoutError, ValueError):
        await ws.close(4401)
