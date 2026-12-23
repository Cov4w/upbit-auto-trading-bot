import pytest

from backend.core.backtest.engine import backtest


def test_trade_and_stress():
    frames = []
    for i in range(500):

        def row(price):
            return {
                "open": price,
                "close": price,
                "low": price - 1,
                "high": price + 1,
                "value": 1e10,
            }

        frames.append(
            {
                "ts": i * 3600,
                "bars": {
                    "KRW-BTC": row(100 + i / 100),
                    "KRW-X": row(100 if i < 480 else 110 if i < 484 else 90),
                },
            }
        )
    result = backtest(frames, cap=20000)
    assert result["gate"] == "HOLD_MISSING_ORDERBOOK"
    assert result["trades"] == 1 and result["stress_return"] < result["net_return"] < 0
    with pytest.raises(ValueError):
        backtest(frames[::2])


def test_walk_forward_excludes_warmup():
    frames = [
        {
            "ts": i * 3600,
            "bars": {
                "KRW-BTC": {"open": 1, "high": 1, "low": 1, "close": 1, "value": 1}
            },
        }
        for i in range(385 * 24)
    ]
    report = backtest(frames, warmup=20 * 24)
    assert report["warmed"] and report["quarters"] == 4 and report["days"] == 365
    assert sum(f["trades"] for f in report["folds"]) == 0
    assert report["gate"] == "HOLD_MISSING_ORDERBOOK"
