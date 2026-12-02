import numpy as np
import pandas as pd
import pytest

from quantlab.backtest import BacktestConfig, buy_and_hold, run_backtest
from quantlab.backtest.costs import COST_PRESETS, CostModel
from quantlab.data.synthetic import make_synthetic_prices


def _flat(n=6):
    idx = pd.date_range("2020-01-01", periods=n, freq="D")
    return pd.DataFrame({"A": 100.0}, index=idx)


def test_flat_preset_matches_phase1_default():
    prices = make_synthetic_prices(n_days=300, n_assets=2, seed=1)
    sig = pd.DataFrame(np.random.default_rng(0).choice([0.0, 1.0], prices.shape), prices.index, prices.columns)
    a = run_backtest(prices, sig, BacktestConfig())
    b = run_backtest(prices, sig, BacktestConfig(cost_model="flat_phase1"))
    np.testing.assert_allclose(a.equity.to_numpy(), b.equity.to_numpy())


def test_min_fee_dominates_small_accounts():
    prices = _flat()
    sig = pd.DataFrame({"A": [1, 1, 0, 0, 1, 1]}, index=prices.index, dtype=float)
    model = CostModel("t", commission_bps=0, half_spread_bps=0, min_fee_usd=5.0)
    res = run_backtest(prices, sig, BacktestConfig(sizing="none", initial_capital=100, cost_model=model))
    # 3 operaciones x USD 5 sobre una cuenta de USD 100
    np.testing.assert_allclose(res.equity.iloc[-1], 100 - 15, atol=1e-9)
    big = run_backtest(prices, sig, BacktestConfig(sizing="none", initial_capital=1e6, cost_model=model))
    np.testing.assert_allclose(big.equity.iloc[-1], 1e6 - 15, atol=1e-6)


def test_vol_slippage_uses_past_volatility_only():
    prices = make_synthetic_prices(n_days=200, seed=2)
    model = COST_PRESETS["global_exchange_taker"]
    r1 = model.rates(prices)
    shocked = prices.copy()
    shocked.iloc[150:] *= np.exp(np.random.default_rng(0).normal(0, 0.3, (50, 1)))
    r2 = model.rates(shocked)
    pd.testing.assert_frame_equal(r1.iloc[:151], r2.iloc[:151])
    assert (r2.iloc[160:] > r1.iloc[160:]).all().all()  # más volatilidad -> más costo


def test_per_asset_spread_and_buy_and_hold_entry():
    model = CostModel("t", commission_bps=10, half_spread_bps=40, asset_half_spread_bps={"A": 0})
    assert model.entry_rate("A") == pytest.approx(0.001)
    assert model.entry_rate("Z") == pytest.approx(0.005)
    prices = _flat(4)
    bh = buy_and_hold(prices, BacktestConfig(cost_model=model))
    np.testing.assert_allclose(bh.equity.iloc[-1], 10_000 * (1 - 0.001))
    np.testing.assert_allclose(bh.costs.sum(), 0.001)


def test_costlier_preset_lowers_equity():
    prices = make_synthetic_prices(n_days=400, seed=3)
    sig = (prices > prices.rolling(20).mean()).astype(float)
    eq = {k: run_backtest(prices, sig, BacktestConfig(cost_model=k)).equity.iloc[-1] for k in COST_PRESETS}
    assert eq["local_broker_retail"] < eq["global_exchange_taker"]
