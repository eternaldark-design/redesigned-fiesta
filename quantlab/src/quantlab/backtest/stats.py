"""Pruebas estadísticas contra el autoengaño.

1. **Bootstrap estacionario por bloques** (Politis y Romano, 1994). Remuestrea
   bloques de longitud aleatoria (media ``block``) para conservar la
   autocorrelación y los clústeres de volatilidad, que un bootstrap i.i.d.
   destruiría. Se usa para el intervalo de confianza de la DIFERENCIA de Sharpe
   entre estrategia y benchmark: los mismos índices se aplican a las dos series,
   así se respeta su correlación.

2. **Probability of Backtest Overfitting (PBO)** con validación cruzada
   combinatoria simétrica (CSCV; Bailey, Borwein, López de Prado y Zhu, 2017).
   Se parte el historial en S bloques. Para cada forma de elegir S/2 bloques como
   "dentro de muestra", se escoge la mejor configuración allí y se mira en qué
   percentil queda en los S/2 bloques restantes. PBO = fracción de casos en que
   la elegida queda por debajo de la mediana fuera de muestra.
   PBO ≈ 0.5 o más significa que elegir "la mejor" no sirve de nada.
"""

from __future__ import annotations

import itertools

import numpy as np
import pandas as pd


def stationary_bootstrap_indices(n: int, block: float, rng: np.random.Generator) -> np.ndarray:
    """Índices de una réplica del bootstrap estacionario (bloques circulares de largo geométrico)."""
    p = 1.0 / block
    idx = np.empty(n, dtype=int)
    idx[0] = rng.integers(n)
    restart = rng.random(n) < p
    starts = rng.integers(n, size=n)
    for t in range(1, n):
        idx[t] = starts[t] if restart[t] else (idx[t - 1] + 1) % n
    return idx


def _sharpe(x: np.ndarray, ppy: int) -> np.ndarray:
    """Sharpe anualizado por columna (o de un vector)."""
    sd = x.std(axis=0, ddof=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(sd > 0, x.mean(axis=0) / sd * np.sqrt(ppy), 0.0)


def bootstrap_sharpe_diff(
    strategy: pd.Series,
    benchmark: pd.Series,
    n_boot: int = 2000,
    block: float = 20.0,
    periods_per_year: int = 365,
    seed: int = 0,
    ci: float = 0.95,
) -> dict:
    """IC del Sharpe(estrategia) − Sharpe(benchmark) y probabilidad bootstrap de que sea <= 0."""
    df = pd.concat([strategy, benchmark], axis=1, join="inner").dropna()
    x = df.to_numpy()
    n = len(x)
    rng = np.random.default_rng(seed)
    point = _sharpe(x, periods_per_year)
    diffs = np.empty(n_boot)
    sh_s = np.empty(n_boot)
    for b in range(n_boot):
        s = _sharpe(x[stationary_bootstrap_indices(n, block, rng)], periods_per_year)
        diffs[b] = s[0] - s[1]
        sh_s[b] = s[0]
    a = (1 - ci) / 2
    return {
        "sharpe_strategy": float(point[0]),
        "sharpe_benchmark": float(point[1]),
        "sharpe_diff": float(point[0] - point[1]),
        "diff_ci_low": float(np.quantile(diffs, a)),
        "diff_ci_high": float(np.quantile(diffs, 1 - a)),
        "p_diff_le_0": float((diffs <= 0).mean()),
        "strategy_sharpe_ci_low": float(np.quantile(sh_s, a)),
        "strategy_sharpe_ci_high": float(np.quantile(sh_s, 1 - a)),
        "n_obs": n,
        "block": block,
        "n_boot": n_boot,
    }


def probability_of_backtest_overfitting(
    returns_matrix: pd.DataFrame, n_blocks: int = 12, periods_per_year: int = 365
) -> dict:
    """PBO por CSCV. ``returns_matrix``: fechas x configuraciones (retornos netos por barra)."""
    if n_blocks % 2:
        raise ValueError("n_blocks debe ser par")
    m = returns_matrix.dropna().to_numpy()
    n_cfg = m.shape[1]
    if n_cfg < 2:
        raise ValueError("Se necesitan al menos 2 configuraciones")
    blocks = np.array_split(np.arange(len(m)), n_blocks)
    logits, oos_ranks, is_best_oos_sharpe = [], [], []
    for combo in itertools.combinations(range(n_blocks), n_blocks // 2):
        is_idx = np.concatenate([blocks[i] for i in combo])
        oos_idx = np.concatenate([blocks[i] for i in range(n_blocks) if i not in combo])
        sr_is = _sharpe(m[is_idx], periods_per_year)
        sr_oos = _sharpe(m[oos_idx], periods_per_year)
        best = int(np.argmax(sr_is))
        # Rango relativo (0, 1) de la elegida fuera de muestra
        rank = (np.sum(sr_oos < sr_oos[best]) + 0.5 * (np.sum(sr_oos == sr_oos[best]) - 1) + 1) / (n_cfg + 1)
        oos_ranks.append(rank)
        logits.append(np.log(rank / (1 - rank)))
        is_best_oos_sharpe.append(sr_oos[best])
    logits = np.asarray(logits)
    return {
        "pbo": float((logits <= 0).mean()),
        "n_combinations": len(logits),
        "n_configs": n_cfg,
        "median_oos_rank": float(np.median(oos_ranks)),
        "mean_oos_sharpe_of_selected": float(np.mean(is_best_oos_sharpe)),
    }
