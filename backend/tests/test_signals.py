import time

import pytest

from backend.core.data.features import features
from backend.core.strategy.regime import regime
from backend.core.strategy.selector import quality, universe
from backend.core.strategy.signals import exit_reason, reject, trail


def test_features():
    def calc(k):
        bars = [{"close": 10 * k, "high": 11 * k, "low": 9 * k}] * 24 + [
            {"close": 12 * k, "high": 15 * k, "low": 10 * k}
        ]
        return features(bars, [{"close": 1}] * 25)

    assert calc(1) == pytest.approx(calc(100))
    assert not reject(calc(1), "BULL")
    assert regime([1] * 19 + [2], -0.03) == "BEAR"
    assert regime([1] * 20, 0) == "NEUTRAL"


def test_trail():
    p = {"high": 100, "stop": 96, "entry_price": 100, "atr": 2, "opened": 0}
    trail(p, 104)
    assert p["stop"] > 100
    assert exit_reason(p, 101, 1, -0.05) == "CRASH"
    assert exit_reason(p, 102, 48 * 3600, 0) == "TIME"


def test_filters(book):
    assert quality(book, time.time(), 6000)
    assert not quality(book, time.time() + 3, 6000)
    assert universe({"KRW-BTC": 1e13, "KRW-X": 1e10, "KRW-Z": 9e9}) == ["KRW-X"]
