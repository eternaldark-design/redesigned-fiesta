r"""Selección de cartera con un algoritmo variacional cuántico (QAOA) **simulado en CPU clásica**.

QUÉ ES REAL, QUÉ ES ANALOGÍA Y QUÉ ES MARKETING
-----------------------------------------------
* **Real:** QAOA (Farhi, Goldstone y Gutmann, 2014) es un algoritmo cuántico
  genuino para problemas de optimización binaria (QUBO). Aquí se simula
  exactamente: el vector de estado tiene 2^N amplitudes complejas y se aplican
  las compuertas del circuito con álgebra lineal.
* **Lo que NO hay:** ventaja cuántica. Simular N qubits cuesta O(2^N) en
  memoria y tiempo, igual que enumerar las 2^N carteras por fuerza bruta, que
  además da el óptimo exacto. Con N <= 20 la fuerza bruta es trivial. El
  simulador solo puede **igualar** al óptimo clásico, nunca superarlo. Por eso
  el módulo incluye ``BruteForceSelector`` y reporta en cuántos rebalanceos
  QAOA encontró el óptimo.
* **Marketing:** cualquier afirmación de que "la computación cuántica predice
  el mercado". El cuello de botella está en **estimar μ** (retornos esperados),
  que es ruidoso, no en optimizar. Un optimizador perfecto aplicado a un μ
  ruidoso solo optimiza el ruido.

PROBLEMA (QUBO)
---------------
Variables z_i ∈ {0, 1} (incluir o no el activo i) y pesos iguales w = z / K:

    C(z) = q · zᵀ Σ z / K²  -  μᵀ z / K  +  P · (Σ_i z_i - K)²

μ y Σ se estiman con los retornos de las últimas ``lookback`` barras (solo el
pasado), anualizados. q es la aversión al riesgo y P la penalización por no
elegir exactamente K activos.

CIRCUITO QAOA DE PROFUNDIDAD p
------------------------------
    |ψ(γ, β)> = Π_{l=1..p} [ e^{-i β_l H_M} e^{-i γ_l H_C} ] |+>^{⊗N}

H_C es diagonal con los costos C(z) normalizados a [0, 1], y H_M = Σ_i X_i es
el mezclador. Los 2p parámetros se optimizan clásicamente (COBYLA) para
minimizar <ψ|H_C|ψ>. Luego se "mide" (se muestrean ``shots`` bitstrings de
|ψ|²) y se elige el de menor costo, igual que en hardware real.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import ClassVar

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from quantlab.strategies.base import Strategy


# ---------------------------------------------------------------------------
# QUBO y solucionadores
# ---------------------------------------------------------------------------


def all_bitstrings(n: int) -> np.ndarray:
    """Matriz (2^n x n) con todas las z. Fila b: z_i = (b >> i) & 1."""
    b = np.arange(2**n)[:, None]
    return ((b >> np.arange(n)) & 1).astype(float)


def portfolio_qubo_costs(
    mu: np.ndarray, cov: np.ndarray, k: int, risk_aversion: float = 1.0, penalty: float | None = None
) -> np.ndarray:
    """Costo C(z) de cada una de las 2^N carteras (vector de longitud 2^N)."""
    n = len(mu)
    Z = all_bitstrings(n)
    var = np.einsum("bi,ij,bj->b", Z, cov, Z) / k**2
    ret = Z @ mu / k
    if penalty is None:
        penalty = 2.0 * (np.abs(mu).max() + risk_aversion * np.abs(cov).max()) + 1e-9
    return risk_aversion * var - ret + penalty * (Z.sum(axis=1) - k) ** 2


class BruteForceSelector:
    """Óptimo exacto por enumeración. Es la referencia clásica que QAOA solo puede igualar."""

    name = "brute_force"

    def solve(self, costs: np.ndarray, n: int) -> tuple[int, dict]:
        best = int(np.argmin(costs))
        return best, {"p_optimal": 1.0, "found_optimum": True}


class RandomSelector:
    """Línea base de control: elige al azar una cartera con el mismo número de activos que el óptimo.

    Si un optimizador "inteligente" no supera claramente a este selector, el objetivo
    que optimiza (μ, Σ estimados) no contiene información útil.
    """

    name = "random"

    def __init__(self, seed: int = 0):
        self.rng = np.random.default_rng(seed)

    def solve(self, costs: np.ndarray, n: int) -> tuple[int, dict]:
        opt = int(np.argmin(costs))
        k = bin(opt).count("1")
        feasible = np.flatnonzero(all_bitstrings(n).sum(axis=1) == k)
        chosen = int(self.rng.choice(feasible))
        return chosen, {"p_optimal": 1.0 / len(feasible), "found_optimum": chosen == opt}


class TopKRandomSelector:
    """Control clásico: elige al azar entre las ``top_k`` carteras de menor costo (casi óptimas).

    Sirve para separar dos explicaciones de un buen resultado de QAOA: ¿es algo
    "cuántico" o es simplemente que una optimización imperfecta sobreajusta menos
    al μ ruidoso? Si este selector clásico logra lo mismo, es lo segundo.
    """

    name = "topk_random"

    def __init__(self, top_k: int = 5, seed: int = 0):
        self.top_k = top_k
        self.rng = np.random.default_rng(seed)

    def solve(self, costs: np.ndarray, n: int) -> tuple[int, dict]:
        order = np.argsort(costs)[: self.top_k]
        chosen = int(self.rng.choice(order))
        return chosen, {"p_optimal": 1.0 / len(order), "found_optimum": chosen == int(order[0])}


def _apply_mixer(psi: np.ndarray, beta: float, n: int) -> np.ndarray:
    """Aplica e^{-iβX} a cada qubit (producto tensorial de rotaciones RX(2β))."""
    c, s = np.cos(beta), -1j * np.sin(beta)
    t = psi.reshape([2] * n)
    for ax in range(n):
        t0 = np.take(t, 0, axis=ax)
        t1 = np.take(t, 1, axis=ax)
        t = np.stack([c * t0 + s * t1, s * t0 + c * t1], axis=ax)
    return t.reshape(-1)


def qaoa_state(gammas, betas, costs_norm: np.ndarray, n: int) -> np.ndarray:
    psi = np.full(2**n, 1 / np.sqrt(2**n), dtype=complex)
    for g, b in zip(gammas, betas):
        psi = psi * np.exp(-1j * g * costs_norm)
        psi = _apply_mixer(psi, b, n)
    return psi


@dataclass
class QAOASelector:
    p: int = 2
    n_restarts: int = 3
    maxiter: int = 150
    shots: int = 256
    seed: int = 0

    name: ClassVar[str] = "qaoa_sim"

    def solve(self, costs: np.ndarray, n: int) -> tuple[int, dict]:
        rng = np.random.default_rng(self.seed)
        lo, hi = costs.min(), costs.max()
        cn = (costs - lo) / (hi - lo) if hi > lo else np.zeros_like(costs)

        def energy(theta):
            psi = qaoa_state(theta[: self.p], theta[self.p :], cn, n)
            return float(np.dot(np.abs(psi) ** 2, cn))

        best_theta, best_e = None, np.inf
        for _ in range(self.n_restarts):
            x0 = np.concatenate([rng.uniform(0, 2 * np.pi, self.p), rng.uniform(0, np.pi, self.p)])
            res = minimize(energy, x0, method="COBYLA", options={"maxiter": self.maxiter})
            if res.fun < best_e:
                best_e, best_theta = res.fun, res.x
        probs = np.abs(qaoa_state(best_theta[: self.p], best_theta[self.p :], cn, n)) ** 2
        probs = probs / probs.sum()
        samples = rng.choice(len(probs), size=self.shots, p=probs)
        chosen = int(samples[np.argmin(costs[samples])])
        opt = int(np.argmin(costs))
        return chosen, {
            "p_optimal": float(probs[opt]),  # probabilidad de medir el óptimo en un solo disparo
            "found_optimum": chosen == opt,
            "expected_cost_norm": best_e,
        }


# ---------------------------------------------------------------------------
# Estrategia
# ---------------------------------------------------------------------------


@dataclass
class VariationalPortfolio(Strategy):
    lookback: int = 90
    rebalance_every: int = 30
    n_select: int = 3
    risk_aversion: float = 1.0
    solver: str = "qaoa"  # "qaoa", "brute"; controles: "random", "topk" (al azar entre las 5 mejores)
    qaoa_p: int = 2
    cash_filter: bool = True  # si el retorno estimado de la cartera elegida <= 0, quedarse en efectivo
    seed: int = 0
    periods_per_year: int = 365

    name: ClassVar[str] = "variational_portfolio"
    diagnostics: list = field(default_factory=list, init=False, repr=False, compare=False)

    def _selector(self):
        if self.solver == "brute":
            return BruteForceSelector()
        if self.solver == "qaoa":
            return QAOASelector(p=self.qaoa_p, seed=self.seed)
        if self.solver == "random":
            return RandomSelector(seed=self.seed)
        if self.solver == "topk":
            return TopKRandomSelector(top_k=5, seed=self.seed)
        raise ValueError("solver debe ser 'qaoa', 'brute', 'random' o 'topk'")

    def generate_signals(self, prices: pd.DataFrame) -> pd.DataFrame:
        self.diagnostics = []
        selector = self._selector()
        log_ret = np.log(prices).diff()
        weights = pd.DataFrame(np.nan, index=prices.index, columns=prices.columns)
        ppy = self.periods_per_year

        for t in range(self.lookback, len(prices), self.rebalance_every):
            window = log_ret.iloc[t - self.lookback + 1 : t + 1]  # termina en t inclusive
            eligible = [c for c in prices.columns if window[c].notna().all()]
            row = pd.Series(0.0, index=prices.columns)
            if eligible:
                k = min(self.n_select, len(eligible))
                mu = window[eligible].mean().to_numpy() * ppy
                cov = window[eligible].cov().to_numpy() * ppy
                n = len(eligible)
                if n > 14:
                    raise ValueError(
                        "La simulación exacta escala como 2^N: como máximo 14 activos elegibles por rebalanceo "
                        "(usa un filtro de liquidez, ver data.universe.point_in_time_eligibility)."
                    )
                costs = portfolio_qubo_costs(mu, cov, k, self.risk_aversion)
                idx, info = selector.solve(costs, n)
                z = all_bitstrings(n)[idx].astype(bool)
                chosen = [c for c, zi in zip(eligible, z) if zi]
                est_ret = float(mu[z].mean()) if z.any() else 0.0
                go_cash = self.cash_filter and est_ret <= 0
                if chosen and not go_cash:
                    row[chosen] = 1.0 / len(chosen)
                self.diagnostics.append(
                    {
                        "date": prices.index[t],
                        "selected": chosen,
                        "est_annual_return": est_ret,
                        "in_cash": bool(go_cash or not chosen),
                        "n_eligible": n,
                        **info,
                    }
                )
            weights.iloc[t] = row.to_numpy()
        return weights.ffill().fillna(0.0)
