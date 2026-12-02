import json

import numpy as np
import pandas as pd
import pytest

from quantlab.data import loader
from quantlab.data.loader import clean_ohlcv, load_ohlcv, to_panel
from quantlab.data.synthetic import make_synthetic_prices


def _fake_raw(n=10, start="2020-01-01"):
    idx = pd.date_range(start, periods=n, freq="D", tz="UTC")
    close = np.linspace(100, 110, n)
    return pd.DataFrame(
        {"Open": close, "High": close + 1, "Low": close - 1, "Close": close, "Volume": 1.0, "Dividends": 0.0},
        index=idx,
    )


def test_clean_ohlcv_normalizes_and_drops_bad_rows():
    raw = _fake_raw()
    raw.iloc[3, raw.columns.get_loc("Close")] = np.nan
    raw.iloc[4, raw.columns.get_loc("Close")] = -1
    out = clean_ohlcv(raw)
    assert list(out.columns) == ["open", "high", "low", "close", "volume"]
    assert out.index.tz is None
    assert len(out) == 8
    assert out.index.is_monotonic_increasing


@pytest.mark.parametrize("fmt", ["parquet", "csv"])
def test_load_ohlcv_uses_cache(tmp_path, monkeypatch, fmt):
    calls = {"n": 0}

    def fake_download(ticker, start, end, interval):
        calls["n"] += 1
        return clean_ohlcv(_fake_raw(30))

    monkeypatch.setattr(loader, "_download_yfinance", fake_download)
    df1 = load_ohlcv("BTC-USD", start="2020-01-01", cache_dir=tmp_path, fmt=fmt)
    df2 = load_ohlcv("BTC-USD", start="2020-01-05", cache_dir=tmp_path, fmt=fmt)
    assert calls["n"] == 1, "la segunda llamada debe salir de la caché"
    assert df2.index[0] == pd.Timestamp("2020-01-05")
    assert len(df1) == 30
    meta = json.loads((tmp_path / "BTC-USD_1d.meta.json").read_text())
    assert meta["rows"] == 30
    # Pedir un inicio anterior al de la caché obliga a descargar de nuevo
    load_ohlcv("BTC-USD", start="2019-01-01", cache_dir=tmp_path, fmt=fmt)
    assert calls["n"] == 2
    # refresh fuerza descarga
    load_ohlcv("BTC-USD", start="2020-01-01", cache_dir=tmp_path, fmt=fmt, refresh=True)
    assert calls["n"] == 3


def test_to_panel_outer_join():
    a = clean_ohlcv(_fake_raw(10, "2020-01-01"))
    b = clean_ohlcv(_fake_raw(5, "2020-01-06"))
    panel = to_panel({"A": a, "B": b})
    assert panel.shape == (10, 2)
    assert panel["B"].isna().sum() == 5


def test_synthetic_is_labelled_and_reproducible():
    p1 = make_synthetic_prices(n_days=100, n_assets=2, seed=1)
    p2 = make_synthetic_prices(n_days=100, n_assets=2, seed=1)
    pd.testing.assert_frame_equal(p1, p2)
    assert "SINTÉTICO" in p1.attrs["source"]
    assert (p1 > 0).all().all()
