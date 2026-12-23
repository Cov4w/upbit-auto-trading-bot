import pytest

from backend.config import Settings
from backend.core.exchange.paper import PaperExchange
from backend.core.trading_bot import TradingBot


def test_no_private(tmp_path):
    cfg = Settings(trade_db_path=tmp_path / "ledger.db")
    bot = TradingBot(cfg)
    assert isinstance(bot.exchange, PaperExchange)
    assert not hasattr(bot.exchange, "balances")
    assert not bot.get_status()["model_enabled"]
    with pytest.raises(RuntimeError):
        TradingBot(Settings(trading_mode="live"))


def test_paper_lifecycle_end_to_end(tmp_path, monkeypatch, book):
    import time

    import backend.core.trading_bot as module
    from backend.core.backtest.gates import paper_report

    now = int(time.time()) // 3600 * 3600 + 10
    monkeypatch.setattr(time, "time", lambda: now)
    book["timestamp"] = now * 1000
    bot = TradingBot(Settings(trade_db_path=tmp_path / "sandbox.db"))
    bot.generation = "test"
    bot.state = "RUNNING"
    with bot.repo.tx() as db:
        bot.repo.put(db, "running", True)
        bot.repo.put(db, "generation", "test")
    monkeypatch.setattr(
        bot.exchange, "books", lambda markets: {m: book for m in markets}
    )
    monkeypatch.setattr(bot, "change", lambda m: 0)
    monkeypatch.setattr(
        module, "confirmed", lambda *args: [{"close": 10}] * 19 + [{"close": 11}]
    )
    bot.markets = ["KRW-X"]
    bot.enter(
        now // 3600,
        [
            (
                -0.1,
                "KRW-X",
                10000,
                {"atr_pct": 0.02, "rs": 0.1, "breakout": 0.01, "rsi": 70},
            )
        ],
    )
    assert bot.positions()[0]["ticker"] == "X"
    bot.state = "MANAGE_ONLY"
    bot.tick()
    book["orderbook_units"][0]["bid_price"] = 9000
    bot.tick()
    assert not bot.positions()
    report = paper_report(bot.repo, bot.cfg.strategy_version, 0)
    assert report["trades"] == 1 and report["gate"] == "FAIL"
    assert report["cost_bp"] == 10
    bot.exchange.client.close()
