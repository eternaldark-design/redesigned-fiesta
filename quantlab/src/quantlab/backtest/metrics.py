"""Métricas de desempeño y pruebas estadísticas básicas contra el sobreajuste.

Todas las métricas se calculan sobre retornos simples **netos de costos**.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

EULER_GAMMA = 0.5772156649015329


def drawdown_series(equity: pd.Series) -> pd.Series:
    """Caída desde el máximo previo, en fracción (valores <= 0)."""
    peak = equity.cummax()
    return equity / peak - 1.0


def performance_metrics(
    returns: pd.Series,
    periods_per_year: int = 365,
    weights: pd.DataFrame | None = None,
    n_trades: int | None = None,
    turnover: pd.Series | None = None,
    risk_free: float = 0.0,
) -> dict:
    """Métricas estándar. ``risk_free`` es la tasa anual libre de riesgo (default 0)."""
    r = returns.dropna()
    n = len(r)
    if n < 2:
        return {"n_bars": n}
    equity = (1 + r).cumprod()
    total = float(equity.iloc[-1] - 1)
    years = n / periods_per_year
    cagr = float(equity.iloc[-1] ** (1 / years) - 1) if equity.iloc[-1] > 0 else -1.0
    vol = float(r.std(ddof=1) * np.sqrt(periods_per_year))
    excess = r - risk_free / periods_per_year
    sd = r.std(ddof=1)
    sharpe = float(excess.mean() / sd * np.sqrt(periods_per_year)) if sd > 0 else 0.0
    downside = r[r < 0].std(ddof=1)
    sortino = float(excess.mean() / downside * np.sqrt(periods_per_year)) if downside and downside > 0 else np.nan
    mdd = float(drawdown_series(equity).min())
    out = {
        "total_return": total,
        "cagr": cagr,
        "ann_vol": vol,
        "sharpe": sharpe,
        "sortino": sortino,
        "max_drawdown": mdd,
        "calmar": cagr / abs(mdd) if mdd < 0 else np.nan,
        "n_bars": n,
        "years": years,
        "skew": float(stats.skew(r)),
        "kurtosis": float(stats.kurtosis(r, fisher=False)),
    }
    if n_trades is not None:
        out["n_trades"] = int(n_trades)
    if weights is not None:
        w = weights.reindex(r.index).fillna(0.0)
        gross = w.abs().sum(axis=1)
        out["exposure_time"] = float((gross > 1e-9).mean())  # fracción del tiempo con posición
        out["avg_gross_exposure"] = float(gross.mean())  # exposición media sobre el capital
    if turnover is not None:
        out["turnover_annual"] = float(turnover.reindex(r.index).fillna(0).sum() / years)
    return out


def compare_to_benchmark(strategy_returns: pd.Series, bench_returns: pd.Series, periods_per_year: int = 365) -> dict:
    """Métricas relativas: exceso de CAGR, beta, correlación, ratio de información."""
    df = pd.concat([strategy_returns, bench_returns], axis=1, join="inner").dropna()
    s, b = df.iloc[:, 0], df.iloc[:, 1]
    ms = performance_metrics(s, periods_per_year)
    mb = performance_metrics(b, periods_per_year)
    active = s - b
    te = float(active.std(ddof=1) * np.sqrt(periods_per_year))
    var_b = b.var(ddof=1)
    return {
        "excess_cagr": ms["cagr"] - mb["cagr"],
        "sharpe_diff": ms["sharpe"] - mb["sharpe"],
        "mdd_diff": ms["max_drawdown"] - mb["max_drawdown"],
        "beta": float(s.cov(b) / var_b) if var_b > 0 else np.nan,
        "correlation": float(s.corr(b)),
        "tracking_error": te,
        "information_ratio": float(active.mean() * periods_per_year / te) if te > 0 else np.nan,
    }


def probabilistic_sharpe_ratio(
    returns: pd.Series, sr_benchmark_annual: float = 0.0, periods_per_year: int = 365
) -> float:
    """PSR (Bailey y López de Prado, 2012): probabilidad de que el Sharpe real supere al umbral.

    Corrige el Sharpe muestral por longitud de la muestra, asimetría y curtosis.
    """
    r = returns.dropna()
    n = len(r)
    if n < 3 or r.std(ddof=1) == 0:
        return np.nan
    sr = r.mean() / r.std(ddof=1)  # por barra
    sr_star = sr_benchmark_annual / np.sqrt(periods_per_year)
    g3 = stats.skew(r)
    g4 = stats.kurtosis(r, fisher=False)
    denom = np.sqrt(max(1 - g3 * sr + (g4 - 1) / 4 * sr**2, 1e-12))
    return float(stats.norm.cdf((sr - sr_star) * np.sqrt(n - 1) / denom))


def expected_max_sharpe(n_trials: int, sr_std: float) -> float:
    """Sharpe máximo esperado por azar entre N pruebas independientes con Sharpe real 0."""
    if n_trials < 2:
        return 0.0
    return float(
        sr_std
        * (
            (1 - EULER_GAMMA) * stats.norm.ppf(1 - 1.0 / n_trials)
            + EULER_GAMMA * stats.norm.ppf(1 - 1.0 / (n_trials * np.e))
        )
    )


def deflated_sharpe_ratio(
    best_returns: pd.Series, trial_sharpes_annual: list[float] | np.ndarray, periods_per_year: int = 365
) -> float:
    """DSR (Bailey y López de Prado, 2014): PSR del mejor resultado frente al máximo esperado por azar.

    Si probaste N combinaciones de parámetros y te quedaste con la mejor, el DSR
    estima la probabilidad de que su Sharpe no se deba solo a la búsqueda. Un
    valor < 0.95 indica que el resultado no es estadísticamente convincente.
    """
    trials = np.asarray(trial_sharpes_annual, dtype=float)
    trials = trials[np.isfinite(trials)]
    if len(trials) < 2:
        return probabilistic_sharpe_ratio(best_returns, 0.0, periods_per_year)
    sr_std_per_bar = trials.std(ddof=1) / np.sqrt(periods_per_year)
    sr0_per_bar = expected_max_sharpe(len(trials), sr_std_per_bar)
    return probabilistic_sharpe_ratio(best_returns, sr0_per_bar * np.sqrt(periods_per_year), periods_per_year)
