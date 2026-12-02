"""Conversión de resultados de USD a soles (PEN).

Un inversor en Lima que fondea en soles enfrenta dos efectos además del
desempeño en USD:

1. **Costo de cambio:** comprar dólares al tipo de venta y venderlos al de
   compra. Se modela como ``fx_spread_bps`` en cada conversión (entrada y,
   para la valoración de liquidación, salida).
2. **Riesgo cambiario:** si el sol se aprecia, el resultado en soles es peor
   que en dólares, y al revés si se deprecia.

Fuente del tipo de cambio: ``PEN=X`` en Yahoo (soles por dólar). No cotiza en
fines de semana; se rellena hacia adelante con el último dato conocido (causal).
"""

from __future__ import annotations

import pandas as pd

from quantlab.data.loader import load_ohlcv


def load_usdpen(start: str = "2018-01-01", **kwargs) -> pd.Series:
    """Serie diaria de soles por dólar (cierre)."""
    s = load_ohlcv("PEN=X", start=start, **kwargs)["close"].rename("USDPEN")
    s.attrs["source"] = "HISTÓRICO REAL: Yahoo Finance (PEN=X, soles por dólar)"
    return s


def align_fx(fx: pd.Series, index: pd.DatetimeIndex) -> pd.Series:
    """Lleva el tipo de cambio al calendario 24/7 rellenando hacia adelante (nunca hacia atrás)."""
    full = fx.reindex(fx.index.union(index)).sort_index().ffill()
    return full.reindex(index)


def equity_in_pen(
    equity_usd: pd.Series,
    usdpen: pd.Series,
    initial_pen: float | None = None,
    fx_spread_bps: float = 50.0,
) -> pd.Series:
    """Valor de liquidación en PEN de una cartera valorada en USD.

    Si se da ``initial_pen``, se supone que el inversor cambió esos soles a
    dólares en la primera fecha (pagando el spread) y se reescala la equity en
    USD para que empiece con ese monto. Cada punto de la serie resultante es lo
    que recibiría en soles si liquidara ese día (pagando el spread otra vez).
    """
    fx = align_fx(usdpen, equity_usd.index)
    first = fx.first_valid_index()
    eq = equity_usd.loc[first:]
    fx = fx.loc[first:]
    s = fx_spread_bps / 1e4
    if initial_pen is not None:
        usd0 = initial_pen / (fx.iloc[0] * (1 + s))
        eq = eq / eq.iloc[0] * usd0
    out = eq * fx * (1 - s)
    out.name = f"{equity_usd.name or 'equity'} (PEN)"
    return out
