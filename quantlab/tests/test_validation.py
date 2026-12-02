import numpy as np
import pandas as pd

from quantlab.backtest import BacktestConfig
from quantlab.backtest.validation import chronological_split, expand_grid, robustness, train_val_test, walk_forward
from quantlab.data.synthetic import make_synthetic_prices
from quantlab.strategies import MovingAverageCross

PRICES = make_synthetic_prices(n_days=1200, seed=21)
GRID = {"fast": [10, 20, 50], "slow": [50, 100, 200]}
CFG = BacktestConfig()


def test_split_is_chronological_and_disjoint():
    p = chronological_split(PRICES.index, 0.5, 0.25)
    assert p["train"][1] < p["validation"][0] <= p["validation"][1] < p["test"][0]
    assert p["test"][1] == PRICES.index[-1]


def test_expand_grid():
    assert len(expand_grid(GRID)) == 9


def test_train_val_test_selects_on_train_only():
    res = train_val_test(MovingAverageCross(), GRID, PRICES, CFG)
    assert res.n_trials == 8  # (50, 50) es inválida
    assert res.best_params == {k: res.table_train.iloc[0][k] for k in GRID}
    # Cambiar precios del período de prueba no puede cambiar los parámetros elegidos
    shocked = PRICES.copy()
    t0 = res.periods["test"][0]
    shocked.loc[t0:] *= np.exp(np.random.default_rng(0).normal(0, 0.2, shocked.loc[t0:].shape))
    res2 = train_val_test(MovingAverageCross(), GRID, shocked, CFG)
    assert res2.best_params == res.best_params


def test_walk_forward_segments_do_not_overlap_and_ignore_future():
    wf = walk_forward(MovingAverageCross(), GRID, PRICES, CFG, train_bars=400, test_bars=200)
    seg = wf.segments
    assert len(seg) >= 3
    assert (pd.to_datetime(seg["test_start"]) > pd.to_datetime(seg["train_end"])).all()
    assert (pd.to_datetime(seg["test_start"]).iloc[1:].to_numpy() > pd.to_datetime(seg["test_end"]).iloc[:-1].to_numpy()).all()
    # Antes del primer tramo de prueba no hay posición
    assert (wf.result.weights.loc[: wf.oos_start].iloc[:-1] == 0).all().all()
    # El primer tramo elige parámetros sin ver el futuro
    shocked = PRICES.copy()
    shocked.iloc[600:] *= 2
    wf2 = walk_forward(MovingAverageCross(), GRID, shocked, CFG, train_bars=400, test_bars=200)
    assert wf.segments.iloc[0].to_dict() == wf2.segments.iloc[0].to_dict()


def test_robustness_summary():
    table, summary = robustness(MovingAverageCross(), GRID, PRICES, CFG, benchmark_sharpe=0.5)
    assert summary["n_combinations"] == len(table) == 8
    assert 0 <= summary["frac_beating_benchmark_sharpe"] <= 1
    assert 0 <= summary["deflated_sharpe_best"] <= 1
