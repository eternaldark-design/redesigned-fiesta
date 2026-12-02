"""Pruebas del motor de backtesting, con énfasis en la ausencia de look-ahead."""

import numpy as np
import pandas as pd
import pytest

from quantlab.backtest import BacktestConfig, buy_and_hold, run_backtest
from quantlab.backtest.metrics import (
    deflated_sharpe_ratio,
    drawdown_series,
    performance_metrics,
    probabilistic_sharpe_ratio,
)
from quantlab.data.synthetic import make_synthetic_prices

NO_COST = BacktestConfig(commission_bps=0, slippage_bps=0, sizing="none")


def _prices(values, name="A"):
    idx = pd.date_range("2020-01-01", periods=len(values), freq="D")
    return pd.DataFrame({name: values}, index=idx, dtype=float)


def test_signal_executes_next_bar():
    """Una señal en t solo afecta al retorno de t+1."""
    prices = _prices([100, 110, 121, 133.1, 146.41])  # +10 % por barra
    sig = pd.DataFrame({"A": [0, 1, 0, 0, 0]}, index=prices.index, dtype=float)
    res = run_backtest(prices, sig, NO_COST)
    # Señal en la barra 1 -> se mantiene durante la barra 2 únicamente
    np.testing.assert_allclose(res.weights["A"].to_numpy(), [0, 0, 1, 0, 0])
    np.testing.assert_allclose(res.returns.to_numpy(), [0, 0, 0.10, 0, 0], atol=1e-12)


def test_lag_zero_is_forbidden():
    prices = _prices([1, 2, 3])
    with pytest.raises(ValueError):
        run_backtest(prices, prices * 0 + 1, BacktestConfig(execution_lag=0))


def test_future_prices_do_not_change_past_results():
    """Alterar precios después de T no puede cambiar equity ni pesos hasta T."""
    prices = make_synthetic_prices(n_days=400, n_assets=2, seed=3)
    rng = np.random.default_rng(0)
    sig = pd.DataFrame(rng.choice([0.0, 1.0], size=prices.shape), index=prices.index, columns=prices.columns)
    cfg = BacktestConfig()  # con vol targeting y costos
    base = run_backtest(prices, sig, cfg)

    T = 250
    shocked = prices.copy()
    shocked.iloc[T + 1 :] *= np.exp(rng.normal(0, 0.3, size=shocked.iloc[T + 1 :].shape))
    alt = run_backtest(shocked, sig, cfg)
    pd.testing.assert_series_equal(base.equity.iloc[: T + 1], alt.equity.iloc[: T + 1])
    pd.testing.assert_frame_equal(base.weights.iloc[: T + 2], alt.weights.iloc[: T + 2])


def test_oracle_signal_only_profits_with_real_lookahead():
    """Con lag correcto, conocer el retorno de HOY no sirve en un paseo aleatorio i.i.d.

    Si el motor filtrara información futura, la señal sign(r_t) daría un Sharpe enorme.
    """
    rng = np.random.default_rng(42)
    r = rng.normal(0, 0.02, 5000)
    prices = _prices(100 * np.cumprod(1 + r))
    rets = prices["A"].pct_change().fillna(0)
    legit = pd.DataFrame({"A": np.sign(rets)}, index=prices.index)  # conocida al cierre de t
    cfg = BacktestConfig(commission_bps=0, slippage_bps=0, sizing="none", allow_short=True)
    sharpe_legit = run_backtest(prices, legit, cfg).metrics()["sharpe"]
    assert abs(sharpe_legit) < 1.0

    cheat = pd.DataFrame({"A": np.sign(rets.shift(-1).fillna(0))}, index=prices.index)  # futuro
    sharpe_cheat = run_backtest(prices, cheat, cfg).metrics()["sharpe"]
    assert sharpe_cheat > 10, "la señal tramposa debe destacar: confirma que la prueba detecta look-ahead"


def test_vol_target_uses_only_past_returns():
    prices = make_synthetic_prices(n_days=300, seed=5)
    sig = pd.DataFrame(1.0, index=prices.index, columns=prices.columns)
    cfg = BacktestConfig(commission_bps=0, slippage_bps=0)
    base = run_backtest(prices, sig, cfg)
    T = 150
    shocked = prices.copy()
    shocked.iloc[T + 1 :] *= 3.0  # salto enorme en el futuro
    alt = run_backtest(shocked, sig, cfg)
    pd.testing.assert_series_equal(
        base.target_weights.iloc[: T + 1, 0], alt.target_weights.iloc[: T + 1, 0]
    )


def test_costs_are_charged_on_turnover():
    prices = _prices([100] * 6)  # precio plano: solo hay costos
    sig = pd.DataFrame({"A": [1, 1, 0, 0, 1, 1]}, index=prices.index, dtype=float)
    cfg = BacktestConfig(commission_bps=10, slippage_bps=15, sizing="none")
    res = run_backtest(prices, sig, cfg)
    # 3 operaciones de tamaño 1 -> 3 * 25 bps
    assert res.n_trades == 3
    np.testing.assert_allclose(res.costs.sum(), 3 * 0.0025)
    np.testing.assert_allclose(res.equity.iloc[-1], 10_000 * (1 - 0.0025) ** 3)


def test_drift_rebalancing_costs_when_holding_partial_weight():
    prices = _prices([100, 100, 120, 90, 100])
    sig = pd.DataFrame({"A": 0.5}, index=prices.index)
    cfg = BacktestConfig(commission_bps=10, slippage_bps=0, sizing="none")
    res = run_backtest(prices, sig, cfg)
    # Mantener 50 % con precio moviéndose exige rebalancear: rotación > la entrada inicial
    assert res.turnover.sum() > 0.5


def test_band_engine_matches_vectorized_when_band_zero_like():
    prices = make_synthetic_prices(n_days=300, n_assets=3, seed=7)
    rng = np.random.default_rng(1)
    sig = pd.DataFrame(rng.choice([0.0, 1.0], size=prices.shape), index=prices.index, columns=prices.columns)
    cfg_vec = BacktestConfig()
    cfg_band = BacktestConfig(rebalance_band=1e-12)
    a = run_backtest(prices, sig, cfg_vec)
    b = run_backtest(prices, sig, cfg_band)
    np.testing.assert_allclose(a.equity.to_numpy(), b.equity.to_numpy(), rtol=1e-9)


def test_band_reduces_turnover():
    prices = make_synthetic_prices(n_days=500, seed=8)
    sig = pd.DataFrame(1.0, index=prices.index, columns=prices.columns)
    a = run_backtest(prices, sig, BacktestConfig())
    b = run_backtest(prices, sig, BacktestConfig(rebalance_band=0.1))
    assert b.turnover.sum() < a.turnover.sum()


def test_gross_leverage_cap_and_long_only():
    prices = make_synthetic_prices(n_days=200, n_assets=4, seed=9)
    sig = pd.DataFrame(-1.0, index=prices.index, columns=prices.columns)
    res = run_backtest(prices, sig, BacktestConfig(sizing="none"))
    assert (res.weights == 0).all().all(), "long-only: las señales cortas se ignoran"
    sig = pd.DataFrame(1.0, index=prices.index, columns=prices.columns)
    res = run_backtest(prices, sig, BacktestConfig(sizing="none", max_gross_leverage=1.0))
    assert res.target_weights.abs().sum(axis=1).max() <= 1.0 + 1e-12


def test_nan_prices_get_zero_weight():
    prices = make_synthetic_prices(n_days=100, n_assets=2, seed=2)
    prices.iloc[:50, 1] = np.nan  # activo aún no listado
    sig = pd.DataFrame(1.0, index=prices.index, columns=prices.columns)
    res = run_backtest(prices, sig, BacktestConfig(sizing="none"))
    assert (res.weights.iloc[:51, 1] == 0).all()
    assert np.isfinite(res.equity).all()


def test_buy_and_hold_matches_price_ratio():
    prices = _prices([100, 105, 95, 130])
    cfg = BacktestConfig(commission_bps=10, slippage_bps=10)
    bh = buy_and_hold(prices, cfg)
    expected = 10_000 * (1 - 0.002) * 130 / 100
    np.testing.assert_allclose(bh.equity.iloc[-1], expected)
    assert bh.n_trades == 1
    # El costo de entrada se refleja en los retornos (métricas coherentes con la equity)
    np.testing.assert_allclose((1 + bh.returns).prod() * 10_000, expected)


def test_metrics_basic_values():
    r = pd.Series([0.1, -0.5, 0.2], index=pd.date_range("2020", periods=3))
    m = performance_metrics(r, periods_per_year=365)
    np.testing.assert_allclose(m["total_return"], 1.1 * 0.5 * 1.2 - 1)
    eq = (1 + r).cumprod()
    np.testing.assert_allclose(m["max_drawdown"], drawdown_series(eq).min())
    np.testing.assert_allclose(m["max_drawdown"], -0.5)


def test_psr_and_dsr_behave():
    rng = np.random.default_rng(0)
    good = pd.Series(rng.normal(0.002, 0.01, 2000))
    noise = pd.Series(rng.normal(0.0, 0.01, 2000))
    assert probabilistic_sharpe_ratio(good) > 0.99
    assert 0.0 < probabilistic_sharpe_ratio(noise) < 0.99
    # Con muchas pruebas, el DSR castiga más que el PSR
    trials = rng.normal(0, 0.5, 200)
    assert deflated_sharpe_ratio(good, trials) <= probabilistic_sharpe_ratio(good)
