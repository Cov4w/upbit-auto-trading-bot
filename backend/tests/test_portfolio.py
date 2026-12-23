from backend.core.backtest.metrics import metrics


def test_equity():
    result = metrics([(0, 1000), (3600, 999), (86400, 1010), (259200, 1020)], [15, -5])
    assert result["mdd"] < 0.002 and result["sharpe"] > 0 and result["pf"] == 3


def test_undefined():
    assert metrics([(0, 100)], [])["sharpe"] is None
