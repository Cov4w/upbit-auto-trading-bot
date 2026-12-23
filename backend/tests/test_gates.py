import pytest

from backend.core.backtest.gates import passes


@pytest.mark.parametrize(
    "days,count,result", [(59, 100, False), (60, 99, False), (60, 100, True)]
)
def test_and(days, count, result):
    assert (
        passes(
            {
                "days": days,
                "trades": count,
                "expectancy": 1,
                "pf": 1.2,
                "mdd": 0.14,
                "degradation_bp": 10,
                "cost_bp": 10,
                "duplicates": 0,
                "unresolved": 0,
            },
            "paper",
        )
        is result
    )


def test_oos():
    report = {
        "days": 365,
        "warmed": True,
        "quarters": 4,
        "trades": 200,
        "pf": 1.2,
        "mdd": 0.14,
        "sharpe": 1.01,
        "expectancy": 0.1,
        "net_return": 0.01,
        "stress_return": 0.001,
        "orderbooks": True,
        "intraday": True,
    }
    assert passes(report, "oos")
    for field, v in [
        ("trades", 199),
        ("orderbooks", False),
        ("sharpe", 1),
        ("stress_return", 0),
        ("pf", float("nan")),
    ]:
        assert not passes({**report, field: v}, "oos")


def test_version_lock(tmp_path):
    import json

    from backend.config import Settings
    from backend.core.backtest.gates import authorize

    path = tmp_path / "evidence.json"
    cfg = Settings(
        trading_mode="live",
        upbit_access_key="fake",
        upbit_secret_key="fake",
        live_approval="stage-a-1",
        gate_report=path,
    )
    common = {
        "strategy_version": "stage-a-1",
        "pf": 1.25,
        "expectancy": 0.1,
        "mdd": 0.12,
    }
    reports = {
        "paper": dict(
            **common,
            trades=100,
            days=60,
            cost_bp=10,
            degradation_bp=2,
            unresolved=0,
            duplicates=0,
        ),
        "oos": dict(
            **common,
            trades=200,
            days=365,
            quarters=4,
            warmed=True,
            sharpe=1.3,
            stress_return=0.03,
            net_return=0.06,
            orderbooks=True,
            intraday=True,
        ),
    }
    path.write_text(json.dumps(reports))
    authorize(cfg)
    reports["paper"]["strategy_version"] = "old"
    path.write_text(json.dumps(reports))
    with pytest.raises(RuntimeError):
        authorize(cfg)
