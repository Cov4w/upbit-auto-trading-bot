from backend.core.data.market_data import candles, confirmed, iso


def test_cache(repo):
    class Feed:
        calls = 0

        def get(self, *args, **kwargs):
            self.calls += 1
            end = 202 if self.calls == 1 else 2
            return [
                {
                    "candle_date_time_utc": iso(i * 3600)[:19],
                    "opening_price": 1,
                    "high_price": 2,
                    "low_price": 1,
                    "trade_price": 1,
                    "candle_acc_trade_volume": 5,
                    "candle_acc_trade_price": 5,
                }
                for i in range(end - 1, 0 if end == 2 else 1, -1)
            ]

    feed = Feed()
    for _ in range(2):
        rows = confirmed(repo, feed, "KRW-X", "minute60", 201, 202 * 3600)
        assert rows[0]["ts"] == 3600 and rows[-1]["ts"] == 201 * 3600
    assert feed.calls == 2
    assert not candles(repo, feed, "KRW-X", "minute60", 201, 202 * 3600, True)
