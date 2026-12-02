import numpy as np
import pandas as pd

from quantlab.backtest import BacktestConfig, run_backtest
from quantlab.data import align_fx, apply_delisting, equity_in_pen, mask_prices, point_in_time_eligibility
from quantlab.data.synthetic import make_synthetic_prices


def test_eligibility_needs_history_and_is_causal():
    p = make_synthetic_prices(n_days=300, n_assets=3, seed=1)
    p.iloc[:100, 2] = np.nan
    e = point_in_time_eligibility(p, min_history=50)
    assert not e.iloc[:49].any().any()
    assert e.iloc[49, 0] and not e.iloc[148, 2] and e.iloc[149, 2]
    shocked = p.copy()
    shocked.iloc[200:] = np.nan  # el futuro no puede cambiar la elegibilidad pasada
    pd.testing.assert_frame_equal(e.iloc[:200], point_in_time_eligibility(shocked, min_history=50).iloc[:200])


def test_liquidity_top_n_filter():
    p = make_synthetic_prices(n_days=200, n_assets=4, seed=2)
    vol = pd.DataFrame({c: 10.0 ** (i + 1) for i, c in enumerate(p.columns)}, index=p.index)
    e = point_in_time_eligibility(p, vol, min_history=30, top_n=2, volume_window=10)
    assert e.iloc[-1].tolist() == [False, False, True, True]
    assert (e.sum(axis=1) <= 2).all()


def test_mask_prices():
    p = make_synthetic_prices(n_days=50, n_assets=2, seed=3)
    e = pd.DataFrame(True, index=p.index, columns=p.columns)
    e.iloc[:10, 0] = False
    m = mask_prices(p, e)
    assert m.iloc[:10, 0].isna().all() and m.iloc[10:, 0].notna().all()


def test_delisting_loss_is_realized():
    p = make_synthetic_prices(n_days=100, n_assets=1, seed=4)
    p.iloc[60:, 0] = np.nan  # deja de cotizar
    d = apply_delisting(p, haircut=0.5, grace_bars=5)
    assert d.iloc[60, 0] == d.iloc[59, 0] * 0.5 and d.iloc[61:, 0].isna().all()
    sig = pd.DataFrame(1.0, index=p.index, columns=p.columns)
    cfg = BacktestConfig(sizing="none", commission_bps=0, slippage_bps=0)
    naive = run_backtest(p, sig, cfg).equity.iloc[-1]
    honest = run_backtest(d, sig, cfg).equity.iloc[-1]
    np.testing.assert_allclose(honest, naive * 0.5)
    # Una serie que llega casi al final no se trata como deslistada
    q = make_synthetic_prices(n_days=100, n_assets=1, seed=4)
    q.iloc[97:, 0] = np.nan
    pd.testing.assert_frame_equal(apply_delisting(q, grace_bars=5), q)


def test_fx_alignment_is_forward_only():
    idx = pd.date_range("2020-01-01", periods=7, freq="D")  # mié..mar
    fx = pd.Series([3.5, 3.6, 3.7], index=pd.to_datetime(["2020-01-01", "2020-01-03", "2020-01-06"]))
    a = align_fx(fx, idx)
    assert a.loc["2020-01-02"] == 3.5 and a.loc["2020-01-05"] == 3.6  # fin de semana = viernes


def test_equity_in_pen():
    idx = pd.date_range("2020-01-01", periods=3, freq="D")
    eq = pd.Series([100.0, 110.0, 121.0], index=idx)
    fx = pd.Series([3.0, 3.3, 3.3], index=idx)
    pen = equity_in_pen(eq, fx, initial_pen=3000, fx_spread_bps=0)
    np.testing.assert_allclose(pen.to_numpy(), [3000, 3630, 3993])
    with_cost = equity_in_pen(eq, fx, initial_pen=3000, fx_spread_bps=50)
    assert with_cost.iloc[0] < 3000  # cambiar y volver a cambiar cuesta
