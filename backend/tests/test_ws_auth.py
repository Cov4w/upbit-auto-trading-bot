import pytest
from starlette.websockets import WebSocketDisconnect


@pytest.mark.parametrize("path", ["live", "logs"])
def test_first_frame(client, users, path):
    for token, code in [("bad", 4401), (users["reader"], 4403)]:
        with client.websocket_connect("/ws/" + path) as ws:
            ws.send_json({"type": "auth", "token": token})
            with pytest.raises(WebSocketDisconnect) as exc:
                ws.receive_json()
            assert exc.value.code == code
    with client.websocket_connect("/ws/" + path) as ws:
        ws.send_json({"type": "auth", "token": users["admin"]})
        assert ws.receive_json()["type"] in ("status", "log")
