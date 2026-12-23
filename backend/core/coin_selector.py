"""Compatibility entry point for the Stage A universe."""

from .strategy.selector import quality, universe


class CoinSelector:
    def __init__(self, learner=None, memory=None, exchange=None):
        self.exchange = exchange

    def refresh_coin_list(self):
        return [m[4:] for m in universe(self.exchange.universe())]

    quality = staticmethod(quality)
