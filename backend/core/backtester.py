from .backtest.engine import backtest, from_file


class Backtester:
    run = staticmethod(backtest)
    from_file = staticmethod(from_file)
