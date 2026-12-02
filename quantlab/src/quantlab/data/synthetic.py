"""Datos sintéticos etiquetados para pruebas y demostraciones sin red.

Todo lo que sale de este módulo es SIMULADO. Lleva la etiqueta en ``df.attrs["source"]``
y no representa ningún activo real.

Modelo: movimiento browniano geométrico con dos regímenes (alcista/bajista) que
cambian según una cadena de Markov, y correlación entre activos mediante un
factor común.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def make_synthetic_prices(
    n_days: int = 2000,
    n_assets: int = 1,
    seed: int = 0,
    start: str = "2018-01-01",
    annual_drift: float = 0.20,
    annual_vol: float = 0.70,
    factor_loading: float = 0.7,
    regime_switch: bool = True,
    periods_per_year: int = 365,
) -> pd.DataFrame:
    """Panel de precios de cierre sintéticos (fechas x activos ``SYN_i``)."""
    rng = np.random.default_rng(seed)
    dt = 1.0 / periods_per_year

    # Regímenes: 0 = alcista, 1 = bajista. Persistencia alta (duración media ~ 200 días).
    regimes = np.zeros(n_days, dtype=int)
    if regime_switch:
        p_stay = 0.995
        for t in range(1, n_days):
            regimes[t] = regimes[t - 1] if rng.random() < p_stay else 1 - regimes[t - 1]
    drift = np.where(regimes == 0, annual_drift + 0.4, annual_drift - 0.8)

    common = rng.standard_normal(n_days)
    idio = rng.standard_normal((n_days, n_assets))
    shocks = factor_loading * common[:, None] + np.sqrt(1 - factor_loading**2) * idio
    log_ret = (drift[:, None] - 0.5 * annual_vol**2) * dt + annual_vol * np.sqrt(dt) * shocks
    log_ret[0] = 0.0
    prices = 100.0 * np.exp(np.cumsum(log_ret, axis=0))

    index = pd.date_range(start, periods=n_days, freq="D", name="date")
    df = pd.DataFrame(prices, index=index, columns=[f"SYN_{i}" for i in range(n_assets)])
    df.attrs["source"] = f"SINTÉTICO (GBM con cambio de régimen, seed={seed}) — no es un activo real"
    return df


def make_synthetic_ohlcv(close: pd.Series, seed: int = 0, intraday_vol: float = 0.02) -> pd.DataFrame:
    """Construye velas OHLCV sintéticas plausibles a partir de una serie de cierres."""
    rng = np.random.default_rng(seed)
    open_ = close.shift(1).fillna(close.iloc[0])
    spread = np.abs(rng.normal(0, intraday_vol, len(close)))
    high = np.maximum(open_, close) * (1 + spread)
    low = np.minimum(open_, close) * (1 - spread)
    volume = rng.lognormal(mean=15, sigma=0.5, size=len(close))
    df = pd.DataFrame({"open": open_, "high": high, "low": low, "close": close, "volume": volume})
    df.attrs["source"] = close.attrs.get("source", "SINTÉTICO")
    return df
