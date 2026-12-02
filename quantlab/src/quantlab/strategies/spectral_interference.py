r"""Estrategia "inspirada en cuántica": oscilador con interferencia de varias frecuencias.

QUÉ ES REALMENTE (honestidad primero)
-------------------------------------
Es un **banco de filtros de demodulación compleja causal**, o sea análisis de
Fourier clásico de ventana exponencial. No hay nada cuántico en el mercado ni en
el cálculo. Lo "cuántico" es una **analogía de notación**: superposición lineal
de amplitudes complejas e intensidad |ψ|² con términos de interferencia. Esa
matemática es la misma de la óptica ondulatoria clásica y del procesamiento de
señales. No hay constante de Planck, ni regla de Born con significado
probabilístico real, ni observables que no conmutan.

MODELO
------
1. Desviación respecto de la tendencia (causal):

       x(t) = ln P(t) - EMA_L[ln P](t)

2. Para cada modo k, con periodo T_k, frecuencia ω_k = 2π / T_k y memoria
   λ_k = exp(-1 / (m · T_k)), se calcula una amplitud compleja de forma recursiva
   (DFT deslizante con ventana exponencial, solo usa el pasado):

       c_k(t) = λ_k c_k(t-1) + (1 - λ_k) x(t) e^{-i ω_k t}

   La componente analítica del modo es  a_k(t) = 2 c_k(t) e^{i ω_k t}.
   Re a_k(t) aproxima la parte de x(t) que oscila con periodo T_k.

3. "Función de onda" (superposición):  ψ(t) = Σ_k a_k(t).

4. Intensidad e interferencia:

       |ψ|² = Σ_k |a_k|² + Σ_{j≠k} a_j a_k*      (términos cruzados = interferencia)

   Visibilidad o coherencia normalizada (por Cauchy–Schwarz, 0 <= V <= 1):

       V(t) = |Σ_k a_k|² / (K Σ_k |a_k|²)

   V ≈ 1 significa que los modos están en fase (interferencia constructiva).
   V ≈ 0 significa que se cancelan (interferencia destructiva).

5. Predicción a un paso: se avanza la fase de cada modo un paso (ω_k) y se mide
   el cambio esperado de la parte real:

       Δx̂(t) = Re Σ_k a_k(t) (e^{i ω_k} - 1)

6. Señal (largo/fuera por defecto):

       z(t) = Δx̂(t) / σ_Δ(t)
       s(t) = +1  si  z(t) > θ   y   V(t) >= V_min
       s(t) = -1  si  z(t) < -θ  y  V(t) >= V_min  y allow_short
       s(t) = 0   en otro caso

   σ_Δ es la raíz cuadrática media móvil de Δx̂ (normalización causal), así θ
   está en unidades de "incremento típico predicho".
   Con ``trend_filter=True`` además se exige x(t) > 0 para ir largo, es decir,
   precio sobre su EMA.

HIPÓTESIS IMPLÍCITA Y POR QUÉ PUEDE FALLAR
------------------------------------------
Supone que hay ciclos con periodo y fase estables durante varias ventanas. En
mercados líquidos los ciclos son en gran parte ruido: el espectro de los
retornos es casi plano. Además, quitar la tendencia hace que la estrategia sea
sobre todo de reversión de ciclos, y en cripto la tendencia ha dominado
históricamente. Hay que esperar que pierda frente a comprar y mantener salvo
evidencia fuera de muestra en contra.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

import numpy as np
import pandas as pd
from scipy.signal import lfilter

from quantlab.strategies.base import Strategy


def _demodulate(x: np.ndarray, period: float, memory: float) -> np.ndarray:
    """Amplitud analítica causal a(t) = 2 c(t) e^{iωt} de un modo. ``x`` sin NaN."""
    omega = 2 * np.pi / period
    lam = np.exp(-1.0 / (memory * period))
    t = np.arange(len(x))
    z = x * np.exp(-1j * omega * t)
    c = lfilter([1 - lam], [1, -lam], z)
    return 2 * c * np.exp(1j * omega * t)


@dataclass
class SpectralInterference(Strategy):
    periods: tuple[float, ...] = (10.0, 20.0, 40.0)
    memory: float = 2.0  # memoria de cada filtro, en múltiplos de su periodo
    trend_span: int = 60  # span de la EMA que define la tendencia que se quita
    entry_threshold: float = 0.0  # θ en unidades de σ_Δ
    min_coherence: float = 0.0  # V_min en [0, 1]
    norm_window: int = 60
    trend_filter: bool = False
    allow_short: bool = False

    name: ClassVar[str] = "spectral_interference"

    def __post_init__(self):
        self.periods = tuple(float(p) for p in self.periods)
        if any(p <= 2 for p in self.periods):
            raise ValueError("Los periodos deben ser > 2 barras (límite de Nyquist)")

    @property
    def warmup(self) -> int:
        return int(max(self.trend_span, self.norm_window, 2 * max(self.periods)))

    def decompose(self, close: pd.Series) -> pd.DataFrame:
        """Diagnóstico de un activo: x, Δx̂ normalizado, visibilidad V y amplitudes de cada modo."""
        close = close.dropna()
        logp = np.log(close)
        x = (logp - logp.ewm(span=self.trend_span, adjust=False).mean()).to_numpy()
        amps = np.vstack([_demodulate(x, p, self.memory) for p in self.periods])  # K x n
        psi = amps.sum(axis=0)
        intensity_sum = (np.abs(amps) ** 2).sum(axis=0)
        K = len(self.periods)
        with np.errstate(invalid="ignore", divide="ignore"):
            visibility = np.where(intensity_sum > 0, np.abs(psi) ** 2 / (K * intensity_sum), 0.0)
        omegas = 2 * np.pi / np.asarray(self.periods)
        dx_hat = np.real((amps * (np.exp(1j * omegas) - 1)[:, None]).sum(axis=0))
        sigma_d = np.sqrt(
            pd.Series(dx_hat**2).rolling(self.norm_window, min_periods=self.norm_window).mean().to_numpy()
        )
        with np.errstate(invalid="ignore", divide="ignore"):
            z = dx_hat / sigma_d
        out = pd.DataFrame(
            {"x": x, "psi_real": np.real(psi), "dx_hat": dx_hat, "z": z, "visibility": visibility},
            index=close.index,
        )
        for p, a in zip(self.periods, amps):
            out[f"amp_T{p:g}"] = np.abs(a)
        return out

    def _signal_one(self, close: pd.Series) -> pd.Series:
        valid = close.dropna()
        sig = pd.Series(0.0, index=close.index)
        if len(valid) <= self.warmup:
            return sig
        d = self.decompose(valid)
        coherent = d["visibility"] >= self.min_coherence
        long_ok = (d["z"] > self.entry_threshold) & coherent
        if self.trend_filter:
            long_ok &= d["x"] > 0
        s = pd.Series(np.where(long_ok, 1.0, 0.0), index=valid.index)
        if self.allow_short:
            short_ok = (d["z"] < -self.entry_threshold) & coherent
            if self.trend_filter:
                short_ok &= d["x"] < 0
            s[short_ok] = -1.0
        s.iloc[: self.warmup] = 0.0
        sig.loc[valid.index] = s
        return sig

    def generate_signals(self, prices: pd.DataFrame) -> pd.DataFrame:
        return pd.DataFrame({c: self._signal_one(prices[c]) for c in prices.columns}, index=prices.index)

