import pytest

from backend.config import Settings
from backend.core.trading_bot import TradingBot


def test_lock_stop(tmp_path, monkeypatch):
    cfg = Settings(trade_db_path=tmp_path / "test.db")
    bot = TradingBot(cfg)
    other = TradingBot(cfg)
    monkeypatch.setattr(bot, "tick", lambda: None)
    bot.start()
    try:
        with pytest.raises(RuntimeError):
            bot.start()
        with pytest.raises(RuntimeError):
            other.start()
        with bot.repo.tx() as db:
            bot.repo.save(db, "KRW-X", {"status": "OPEN"})
        bot.stop()
        assert bot.state == "MANAGE_ONLY"
    finally:
        bot.stop(True)
    assert bot.state == "STOPPED"


def test_no_self_join(tmp_path, monkeypatch):
    bot = TradingBot(Settings(trade_db_path=tmp_path / "test.db"))
    monkeypatch.setattr(bot, "tick", bot.stop)
    bot.start()
    bot.worker.join(2)
    assert not bot.worker.is_alive()


def test_quarantine_manual_and_error(tmp_path, monkeypatch):
    bot = TradingBot(Settings(trade_db_path=tmp_path / "manual.db"))
    bot.live = True
    with bot.repo.tx() as db:
        bot.repo.save(db, "KRW-X", {"amount": "3", "status": "OPEN"})

    def fail():
        raise TimeoutError()

    monkeypatch.setattr(bot.exchange, "balances", fail, raising=False)
    with pytest.raises(TimeoutError):
        bot.synchronize()
    assert bot.repo.snapshot()[0]["KRW-X"]["status"] == "OPEN"
    monkeypatch.setattr(
        bot.exchange, "balances", lambda: {"X": ("5", "0"), "Y": ("2", "0")}
    )
    assert not bot.synchronize()
    p = bot.repo.snapshot()[0]
    assert list(p) == ["KRW-X"] and p["KRW-X"] == {
        "amount": "3",
        "status": "QUARANTINED",
    }
