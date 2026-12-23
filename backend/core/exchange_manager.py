"""Legacy quotation facade. Order placement must go through ExecutionEngine."""

from backend.config import settings

from .data.market_data import candles
from .data.repository import Repository
from .exchange.base import Quotes


class ExchangeManager(Quotes):
    def __init__(self, exchange_name="upbit", access_key=None, secret_key=None):
        if exchange_name != "upbit":
            raise ValueError("Stage A supports KRW Upbit only")
        super().__init__()
        self.repo = Repository(settings.trade_db_path, "quotes", 0)

    def get_ohlcv(self, ticker, interval="day"):
        return candles(self.repo, self, "KRW-" + ticker, interval, 200)

    def get_current_price(self, ticker):
        return self.get("ticker", "ticker", markets="KRW-" + ticker)[0]["trade_price"]

    def get_tickers(self):
        return [m[4:] for m in self.universe()]

    def get_orderbook_bid_price(self, ticker):
        market = "KRW-" + ticker
        return self.books([market])[market]["orderbook_units"][0]["bid_price"]
