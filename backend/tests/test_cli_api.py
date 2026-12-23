import json
import subprocess
import sys


def test_cli_api(client, admin):
    path = client.app.state.trading_bot.repo.path.with_name("replay.json")
    path.write_text(
        json.dumps(
            [
                {
                    "ts": 0,
                    "bars": {
                        "KRW-BTC": {
                            "open": 1,
                            "high": 1,
                            "low": 1,
                            "close": 1,
                            "value": 1,
                        }
                    },
                }
            ]
        )
    )
    cli = json.loads(
        subprocess.check_output(
            [sys.executable, "run_backtest.py", "--days", "365", "--input", str(path)]
        )
    )
    api = client.post(
        "/api/bot/backtest/run?days=365&async_mode=false", headers=admin
    ).json()
    assert api["data"]["results"] == cli


def test_local_module_start(tmp_path):
    import os

    env = {**os.environ, "TRADE_DB_PATH": str(tmp_path / "local.db")}
    subprocess.run(
        [
            sys.executable,
            "-c",
            """from main import app
from fastapi.testclient import TestClient
with TestClient(app) as client:
    assert app.state.trading_bot.cfg.trading_mode=='paper'
    assert client.get('/api/health').status_code==200
    assert client.get('/api/bot/status').status_code==401
""",
        ],
        cwd="backend",
        env=env,
        check=True,
    )
