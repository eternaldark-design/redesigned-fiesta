import numpy as np
import pandas as pd

from quantlab.backtest.stats import (
    bootstrap_sharpe_diff,
    probability_of_backtest_overfitting,
    stationary_bootstrap_indices,
)


def test_bootstrap_indices_shape_and_blocks():
    rng = np.random.default_rng(0)
    idx = stationary_bootstrap_indices(1000, 20.0, rng)
    assert idx.min() >= 0 and idx.max() < 1000 and len(idx) == 1000
    consecutive = np.mean(np.diff(idx) % 1000 == 1)
    assert 0.9 < consecutive < 0.99  # ~ 1 - 1/20


def test_sharpe_diff_detects_real_edge_and_noise():
    rng = np.random.default_rng(1)
    idx = pd.date_range("2018", periods=2000)
    bench = pd.Series(rng.normal(0.0005, 0.03, 2000), idx)
    better = bench + pd.Series(rng.normal(0.002, 0.005, 2000), idx)
    r = bootstrap_sharpe_diff(better, bench, n_boot=300)
    assert r["diff_ci_low"] > 0 and r["p_diff_le_0"] < 0.05
    noise = bench + pd.Series(rng.normal(0, 0.01, 2000), idx)
    r2 = bootstrap_sharpe_diff(noise, bench, n_boot=300)
    assert r2["diff_ci_low"] < 0 < r2["diff_ci_high"]


def test_pbo_high_for_pure_noise_low_for_real_signal():
    rng = np.random.default_rng(2)
    noise = pd.DataFrame(rng.normal(0, 0.02, (1200, 20)))
    pbo_noise = probability_of_backtest_overfitting(noise, n_blocks=10)["pbo"]
    assert 0.3 < pbo_noise < 0.7
    good = noise.copy()
    good[0] += 0.004  # una configuración con ventaja real y persistente
    assert probability_of_backtest_overfitting(good, n_blocks=10)["pbo"] < 0.1
