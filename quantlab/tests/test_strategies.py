"""Pruebas de estrategias: causalidad (sin look-ahead) y corrección del simulador QAOA."""

import numpy as np
import pandas as pd
import pytest

from quantlab.data.synthetic import make_synthetic_prices
from quantlab.strategies import AlwaysLong, MovingAverageCross, SpectralInterference, VariationalPortfolio
from quantlab.strategies.variational_portfolio import (
    BruteForceSelector,
    QAOASelector,
    all_bitstrings,
    portfolio_qubo_costs,
    qaoa_state,
)

PRICES_1 = make_synthetic_prices(n_days=500, n_assets=1, seed=11)
PRICES_N = make_synthetic_prices(n_days=400, n_assets=5, seed=12)
PRICES_N.iloc[:120, 4] = np.nan  # un activo que se lista tarde


def _assert_causal(strategy, prices, cut_points):
    """La señal en t calculada con todo el historial debe coincidir con la calculada con prices[:t]."""
    full = strategy.generate_signals(prices)
    for t in cut_points:
        partial = strategy.generate_signals(prices.iloc[: t + 1])
        pd.testing.assert_series_equal(full.iloc[t], partial.iloc[-1], check_names=False, atol=1e-10)


@pytest.mark.parametrize(
    "strategy",
    [
        MovingAverageCross(fast=10, slow=50),
        SpectralInterference(),
        SpectralInterference(periods=(7, 14), min_coherence=0.5, trend_filter=True, allow_short=True),
        AlwaysLong(),
    ],
    ids=["ma", "spectral", "spectral_variant", "always_long"],
)
def test_single_asset_strategies_are_causal(strategy):
    _assert_causal(strategy, PRICES_1, [130, 200, 333, 499])
    _assert_causal(strategy, PRICES_N, [150, 260, 399])


def test_future_shock_does_not_change_past_signals():
    s = SpectralInterference()
    base = s.generate_signals(PRICES_1)
    shocked = PRICES_1.copy()
    shocked.iloc[300:] *= 5
    alt = s.generate_signals(shocked)
    pd.testing.assert_frame_equal(base.iloc[:300], alt.iloc[:300])


def test_variational_portfolio_is_causal():
    strat = VariationalPortfolio(lookback=60, rebalance_every=20, n_select=2, solver="brute")
    _assert_causal(strat, PRICES_N, [100, 180, 260])


def test_ma_cross_values():
    prices = pd.DataFrame({"A": np.r_[np.linspace(100, 50, 60), np.linspace(50, 150, 60)]})
    sig = MovingAverageCross(fast=5, slow=20).generate_signals(prices)
    assert (sig.iloc[:19] == 0).all().all()
    assert sig["A"].iloc[50] == 0  # tendencia bajista
    assert sig["A"].iloc[-1] == 1  # tendencia alcista
    with pytest.raises(ValueError):
        MovingAverageCross(fast=20, slow=10).generate_signals(prices)


def test_spectral_detects_pure_cycle_direction():
    """Con un ciclo puro conocido, Δx̂ debe tener el signo de la derivada real (con desfase pequeño)."""
    n, T = 800, 20.0
    t = np.arange(n)
    prices = pd.DataFrame({"A": 100 * np.exp(0.1 * np.sin(2 * np.pi * t / T))})
    strat = SpectralInterference(periods=(T,), memory=3.0, trend_span=400)
    d = strat.decompose(prices["A"])
    true_dx = np.diff(0.1 * np.sin(2 * np.pi * t / T), append=np.nan)  # x(t+1)-x(t)
    agree = np.sign(d["dx_hat"].to_numpy()[400:-1]) == np.sign(true_dx[400:-1])
    assert agree.mean() > 0.8
    assert d["visibility"].iloc[-1] == pytest.approx(1.0)  # un solo modo: V = 1


def test_visibility_bounds():
    d = SpectralInterference().decompose(PRICES_1["SYN_0"])
    v = d["visibility"].iloc[100:]
    assert (v >= -1e-12).all() and (v <= 1 + 1e-12).all()


def test_qaoa_state_normalized_and_mixer_unitary():
    n = 4
    costs = np.random.default_rng(0).random(2**n)
    psi = qaoa_state([0.7, 1.3], [0.4, 0.9], costs, n)
    assert np.isclose(np.vdot(psi, psi).real, 1.0)
    # Con γ = 0 y β = 0 el estado es la superposición uniforme
    psi0 = qaoa_state([0.0], [0.0], costs, n)
    assert np.allclose(np.abs(psi0) ** 2, 1 / 2**n)


def test_qubo_penalty_enforces_cardinality():
    rng = np.random.default_rng(1)
    mu = rng.normal(0.5, 0.3, 6)
    a = rng.normal(size=(6, 6))
    cov = a @ a.T / 6 * 0.5
    costs = portfolio_qubo_costs(mu, cov, k=3)
    best = all_bitstrings(6)[np.argmin(costs)]
    assert best.sum() == 3


def test_qaoa_finds_or_approaches_brute_force_optimum():
    rng = np.random.default_rng(2)
    n = 6
    mu = rng.normal(0.5, 0.5, n)
    a = rng.normal(size=(n, n))
    cov = a @ a.T / n * 0.3
    costs = portfolio_qubo_costs(mu, cov, k=2)
    opt, _ = BruteForceSelector().solve(costs, n)
    chosen, info = QAOASelector(p=2, seed=0).solve(costs, n)
    # QAOA amplifica la probabilidad del óptimo sobre la uniforme 1/2^n
    assert info["p_optimal"] > 1 / 2**n
    # Con 256 disparos, el mejor costo muestreado debe ser el óptimo o muy cercano
    assert costs[chosen] <= np.sort(costs)[2]


def test_variational_weights_sum_to_one_or_cash():
    strat = VariationalPortfolio(lookback=60, rebalance_every=30, n_select=2, solver="qaoa", qaoa_p=1)
    w = strat.generate_signals(PRICES_N)
    sums = w.sum(axis=1).round(10)
    assert set(sums.unique()) <= {0.0, 1.0}
    assert len(strat.diagnostics) > 0
    # El activo no listado no se elige antes de tener lookback completo de datos
    assert (w.iloc[:180, 4] == 0).all()


def test_random_selector_respects_cardinality_and_seed():
    from quantlab.strategies.variational_portfolio import RandomSelector

    rng = np.random.default_rng(3)
    mu = rng.normal(0.5, 0.3, 6)
    cov = np.eye(6) * 0.2
    costs = portfolio_qubo_costs(mu, cov, k=2)
    picks = [RandomSelector(seed=s).solve(costs, 6)[0] for s in range(20)]
    assert all(all_bitstrings(6)[p].sum() == 2 for p in picks)
    assert len(set(picks)) > 3
    w = VariationalPortfolio(lookback=60, rebalance_every=30, n_select=2, solver="random", seed=1).generate_signals(PRICES_N)
    assert set(w.sum(axis=1).round(10).unique()) <= {0.0, 1.0}


def test_topk_selector_picks_among_best():
    from quantlab.strategies.variational_portfolio import TopKRandomSelector

    costs = np.arange(64, dtype=float)[::-1]  # el mejor es el índice 63
    picks = {TopKRandomSelector(top_k=3, seed=s).solve(costs, 6)[0] for s in range(30)}
    assert picks <= {63, 62, 61} and len(picks) > 1
