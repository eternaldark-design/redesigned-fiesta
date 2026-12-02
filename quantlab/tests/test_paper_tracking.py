"""El paper trading, procesado vela a vela, debe reproducir al backtest vectorizado."""

import json

import pytest

from quantlab.data.synthetic import make_synthetic_prices
from quantlab.paper.tracking import PortfolioSpec, load_portfolios, tracking_report


@pytest.mark.parametrize("cost_model", ["flat_phase1", "global_exchange_taker", "local_broker_retail"])
@pytest.mark.parametrize("strategy,params", [("ma_cross", {"fast": 5, "slow": 20}), ("always_long", {})])
def test_paper_matches_backtest(tmp_path, cost_model, strategy, params):
    prices = make_synthetic_prices(n_days=260, n_assets=1, seed=5)
    spec = PortfolioSpec(name="t", strategy=strategy, params=params, tickers=list(prices.columns),
                         cost_model=cost_model)
    trader = spec.trader(tmp_path, min_trade_value=0.0)
    for end in range(140, len(prices) + 1):
        trader.step(prices.iloc[:end])
    rep = tracking_report(spec, prices, tmp_path)
    assert rep["status"] == "ok" and rep["n_bars"] == 121
    # Diferencias residuales: aproximación de primer orden del deslizamiento en el llenado
    assert rep["max_abs_tracking_diff"] < 0.001, rep


def test_example_portfolio_file_loads(tmp_path):
    specs = load_portfolios("paper_portfolios.example.json")
    assert {s.strategy for s in specs} == {"ma_cross", "spectral_interference", "always_long"}
    for s in specs:
        s.build_strategy()
        s.build_config()
