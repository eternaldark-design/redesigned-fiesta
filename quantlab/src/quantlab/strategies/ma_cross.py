"""Baseline clásico: cruce de medias móviles simples.

    s(t) = +1  si SMA_fast(t) > SMA_slow(t)
           0   (o -1 si allow_short) en caso contrario

Es una regla de seguimiento de tendencia muy conocida. Se incluye como vara de
medir: si una estrategia "cuántica" no supera a esto, no aporta nada.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

import numpy as np
import pandas as pd

from quantlab.strategies.base import Strategy


@dataclass
class MovingAverageCross(Strategy):
    fast: int = 20
    slow: int = 100
    allow_short: bool = False

    name: ClassVar[str] = "ma_cross"

    def generate_signals(self, prices: pd.DataFrame) -> pd.DataFrame:
        if self.fast >= self.slow:
            raise ValueError("fast debe ser menor que slow")
        f = prices.rolling(self.fast, min_periods=self.fast).mean()
        s = prices.rolling(self.slow, min_periods=self.slow).mean()
        short_value = -1.0 if self.allow_short else 0.0
        sig = pd.DataFrame(np.where(f > s, 1.0, short_value), index=prices.index, columns=prices.columns)
        return sig.where(s.notna(), 0.0)
