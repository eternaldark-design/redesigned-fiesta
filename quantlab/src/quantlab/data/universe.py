"""Universos "point-in-time" para reducir el sesgo de supervivencia.

El sesgo de supervivencia aparece cuando el universo se elige con información
de hoy (las monedas que siguen vivas y grandes). La mitigación estándar es
definir el universo con información disponible **en la fecha de inicio** y
mantenerlo, aunque después algunas monedas se hundan.

``TOP20_2018_01`` reconstruye aproximadamente el top 20 por capitalización a
inicios de enero de 2018, sin stablecoins. Es una reconstrucción de memoria
basada en rankings públicos de esa época: el orden exacto y los últimos puestos
pueden variar según la fuente y el día. Verifícala con una instantánea
histórica (p. ej. coinmarketcap.com/historical/20180107/) si la vas a usar en
serio.

Sesgo residual conocido: IOTA (MIOTA) y NANO (XRB) estaban en ese top 20 y no
tienen historia en Yahoo para 2018. Ambas cayeron más de 90 %, así que excluirlas
sigue favoreciendo un poco a los benchmarks.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

TOP20_2018_01 = [
    "BTC-USD", "ETH-USD", "XRP-USD", "BCH-USD", "ADA-USD", "LTC-USD", "XEM-USD", "XLM-USD",
    # "MIOTA-USD" — sin datos 2018 en Yahoo
    "DASH-USD", "NEO-USD", "EOS-USD", "XMR-USD", "TRX-USD", "BTG-USD", "ICX-USD", "QTUM-USD",
    "ETC-USD", "LSK-USD",
    # "XRB-USD" (NANO) — sin datos 2018 en Yahoo
]
TOP20_2018_01_MISSING = ["MIOTA (IOTA)", "XRB (NANO)"]


def point_in_time_eligibility(
    prices: pd.DataFrame,
    volumes: pd.DataFrame | None = None,
    min_history: int = 90,
    top_n: int | None = None,
    volume_window: int = 30,
) -> pd.DataFrame:
    """Máscara booleana (fechas x activos): ¿el activo es invertible en t con información hasta t?

    * Requiere ``min_history`` precios válidos acumulados.
    * Si se dan volúmenes y ``top_n``, además debe estar entre los ``top_n`` por
      volumen en dólares (mediana móvil de ``volume_window`` barras). Es un filtro
      de liquidez causal: un activo que se vuelve ilíquido sale del universo.
    """
    has_hist = prices.notna().cumsum() >= min_history
    elig = has_hist & prices.notna()
    if volumes is not None and top_n is not None:
        dollar_vol = (prices * volumes.reindex_like(prices)).rolling(volume_window, min_periods=volume_window).median()
        dollar_vol = dollar_vol.where(elig)
        rank = dollar_vol.rank(axis=1, ascending=False, method="first")
        elig &= rank <= top_n
    return elig


def mask_prices(prices: pd.DataFrame, eligible: pd.DataFrame) -> pd.DataFrame:
    """Precios con NaN donde el activo no es elegible. Se usa para GENERAR señales.

    El backtest debe correrse con los precios completos: así, si una posición
    abierta deja de ser elegible, se valora correctamente hasta que se cierra.
    """
    out = prices.where(eligible.reindex_like(prices).fillna(False))
    out.attrs = dict(prices.attrs)
    return out


def apply_delisting(prices: pd.DataFrame, haircut: float = 0.5, grace_bars: int = 7) -> pd.DataFrame:
    """Hace explícita la pérdida de un activo que deja de cotizar antes del final del panel.

    Si la serie de un activo termina más de ``grace_bars`` barras antes del final,
    se agrega una barra extra con precio = último × (1 − haircut). Representa
    que la salida forzada se hace con una pérdida. Sin esto, el motor trataría
    los días sin precio como retorno 0 y la posición "desaparecería" sin costo,
    lo que es un sesgo optimista.
    """
    out = prices.copy()
    n = len(out)
    for col in out.columns:
        valid = np.flatnonzero(out[col].notna().to_numpy())
        if len(valid) == 0:
            continue
        last = valid[-1]
        if last < n - 1 - grace_bars:
            out.iloc[last + 1, out.columns.get_loc(col)] = out.iloc[last][col] * (1 - haircut)
    out.attrs = dict(prices.attrs)
    return out
