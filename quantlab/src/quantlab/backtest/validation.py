"""Validación fuera de muestra: separación temporal, walk-forward y robustez de parámetros.

Reglas que este módulo impone para reducir el sobreajuste:

1. **Orden temporal estricto.** Nunca se mezclan fechas futuras en el entrenamiento.
2. **El conjunto de prueba se mira una sola vez.** Los parámetros se eligen en
   entrenamiento, se revisan en validación y solo al final se reporta la prueba.
   Si después de ver la prueba cambias la estrategia, la prueba deja de ser
   fuera de muestra.
3. **Se cuenta cuántas combinaciones se probaron** y se reporta el Deflated Sharpe
   Ratio, que penaliza la búsqueda.

Nota técnica: las señales se calculan una vez sobre todo el historial y luego se
recortan por período. Esto es válido **solo porque las estrategias son
causales**, y las pruebas de ``tests/test_strategies.py`` lo verifican. Así el
período de prueba tiene historial previo para el "calentamiento" de indicadores
sin filtrar información futura.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass

import numpy as np
import pandas as pd

from quantlab.backtest.engine import BacktestConfig, BacktestResult, run_backtest
from quantlab.backtest.metrics import deflated_sharpe_ratio
from quantlab.strategies.base import Strategy


def chronological_split(index: pd.DatetimeIndex, train_frac: float = 0.5, val_frac: float = 0.25) -> dict:
    """Divide un índice temporal en entrenamiento, validación y prueba, sin barajar."""
    if not 0 < train_frac < 1 or not 0 <= val_frac < 1 or train_frac + val_frac >= 1:
        raise ValueError("Fracciones inválidas")
    n = len(index)
    i_tr = int(n * train_frac)
    i_va = int(n * (train_frac + val_frac))
    return {
        "train": (index[0], index[i_tr - 1]),
        "validation": (index[i_tr], index[i_va - 1]),
        "test": (index[i_va], index[-1]),
    }


def expand_grid(param_grid: dict[str, list]) -> list[dict]:
    keys = list(param_grid)
    return [dict(zip(keys, vals)) for vals in itertools.product(*(param_grid[k] for k in keys))]


def _key(params: dict) -> tuple:
    return tuple(sorted((k, str(v)) for k, v in params.items()))


def run_grid(
    strategy: Strategy, param_grid: dict[str, list], prices: pd.DataFrame, config: BacktestConfig
) -> dict[tuple, tuple[dict, BacktestResult]]:
    """Ejecuta un backtest completo por combinación válida. Las inválidas se omiten."""
    out = {}
    for params in expand_grid(param_grid):
        try:
            strat = strategy.with_params(**params)
            sig = strat.generate_signals(prices)
        except ValueError:
            continue
        out[_key(params)] = (params, run_backtest(prices, sig, config, name=strat.label()))
    return out


MIN_EXPOSURE = 0.10


def grid_table(
    grid: dict[tuple, tuple[dict, BacktestResult]],
    start=None,
    end=None,
    metric: str = "sharpe",
    min_exposure: float = MIN_EXPOSURE,
) -> pd.DataFrame:
    """Tabla de la grilla ordenada: primero las combinaciones elegibles, luego por la métrica.

    Elegible = estuvo invertida al menos ``min_exposure`` del tiempo. Sin esta
    regla, maximizar Sharpe tiende a elegir configuraciones que casi nunca operan
    (pocas operaciones afortunadas = Sharpe alto y estadísticamente vacío).
    """
    rows = []
    for params, res in grid.values():
        m = res.metrics(start, end)
        rows.append({**params, **{k: m.get(k) for k in ("sharpe", "cagr", "max_drawdown", "n_trades", "exposure_time")}})
    df = pd.DataFrame(rows)
    df["eligible"] = df["exposure_time"].fillna(0) >= min_exposure
    return df.sort_values(["eligible", metric], ascending=[False, False]).reset_index(drop=True)


@dataclass
class SplitResult:
    best_params: dict
    table_train: pd.DataFrame
    metrics: dict  # {"train": {...}, "validation": {...}, "test": {...}}
    result: BacktestResult
    periods: dict
    n_trials: int
    dsr_train: float


def train_val_test(
    strategy: Strategy,
    param_grid: dict[str, list],
    prices: pd.DataFrame,
    config: BacktestConfig,
    train_frac: float = 0.5,
    val_frac: float = 0.25,
    metric: str = "sharpe",
) -> SplitResult:
    """Elige parámetros SOLO con entrenamiento y reporta validación y prueba."""
    periods = chronological_split(prices.index, train_frac, val_frac)
    grid = run_grid(strategy, param_grid, prices, config)
    tr_start, tr_end = periods["train"]
    table = grid_table(grid, tr_start, tr_end, metric)
    best = {k: table.iloc[0][k] for k in expand_grid(param_grid)[0]}
    best = _coerce_like(best, param_grid)
    params, res = grid[_key(best)]
    metrics = {name: res.metrics(*bounds) for name, bounds in periods.items()}
    dsr = deflated_sharpe_ratio(
        res.returns.loc[tr_start:tr_end], table[metric].to_numpy(), config.periods_per_year
    )
    return SplitResult(params, table, metrics, res, periods, len(grid), dsr)


def _coerce_like(best: dict, param_grid: dict) -> dict:
    """Devuelve el valor original del grid (evita que pandas convierta tuplas o enteros)."""
    out = {}
    for k, v in best.items():
        for cand in param_grid[k]:
            if str(cand) == str(v) or (isinstance(v, (int, float, np.number)) and cand == v):
                out[k] = cand
                break
        else:
            out[k] = v
    return out


@dataclass
class WalkForwardResult:
    result: BacktestResult  # backtest con señales cosidas fuera de muestra
    segments: pd.DataFrame
    oos_start: pd.Timestamp

    def oos_metrics(self) -> dict:
        return self.result.metrics(self.oos_start, None)


def walk_forward(
    strategy: Strategy,
    param_grid: dict[str, list],
    prices: pd.DataFrame,
    config: BacktestConfig,
    train_bars: int = 730,
    test_bars: int = 180,
    anchored: bool = False,
    metric: str = "sharpe",
) -> WalkForwardResult:
    """Walk-forward: optimiza en una ventana, opera la siguiente y avanza.

    Las señales de cada tramo de prueba vienen de los parámetros elegidos con la
    ventana anterior. Se cosen y se corre UN backtest. Así los costos de cambiar
    de parámetros entre tramos también se cobran.
    """
    grid = run_grid(strategy, param_grid, prices, config)
    signals_cache: dict[tuple, pd.DataFrame] = {}
    idx = prices.index
    stitched = pd.DataFrame(0.0, index=idx, columns=prices.columns)
    rows = []
    start = 0
    while start + train_bars < len(idx):
        tr0 = 0 if anchored else start
        tr1 = start + train_bars - 1
        te0, te1 = tr1 + 1, min(tr1 + test_bars, len(idx) - 1)
        table = grid_table(grid, idx[tr0], idx[tr1], metric)
        best = _coerce_like({k: table.iloc[0][k] for k in expand_grid(param_grid)[0]}, param_grid)
        key = _key(best)
        if key not in signals_cache:
            signals_cache[key] = strategy.with_params(**best).generate_signals(prices)
        stitched.iloc[te0 : te1 + 1] = signals_cache[key].iloc[te0 : te1 + 1].to_numpy()
        _, best_res = grid[key]
        rows.append(
            {
                "train_start": idx[tr0].date(),
                "train_end": idx[tr1].date(),
                "test_start": idx[te0].date(),
                "test_end": idx[te1].date(),
                **{f"param_{k}": v for k, v in best.items()},
                "train_sharpe": table.iloc[0][metric],
                "test_sharpe_isolated": best_res.metrics(idx[te0], idx[te1]).get("sharpe"),
            }
        )
        start += test_bars
        if te1 >= len(idx) - 1:
            break
    oos_start = pd.Timestamp(rows[0]["test_start"])
    res = run_backtest(prices, stitched, config, name=f"{strategy.name} walk-forward")
    return WalkForwardResult(res, pd.DataFrame(rows), oos_start)


def robustness(
    strategy: Strategy,
    param_grid: dict[str, list],
    prices: pd.DataFrame,
    config: BacktestConfig,
    benchmark_sharpe: float,
    start=None,
    end=None,
) -> tuple[pd.DataFrame, dict]:
    """Evalúa toda la grilla en un período y resume la estabilidad.

    Una estrategia robusta muestra una "meseta" de buenos resultados alrededor de
    sus parámetros, no un pico aislado.
    """
    grid = run_grid(strategy, param_grid, prices, config)
    table = grid_table(grid, start, end)
    sharpes = table["sharpe"].to_numpy(dtype=float)
    best_params = _coerce_like({k: table.iloc[0][k] for k in expand_grid(param_grid)[0]}, param_grid)
    best_res = grid[_key(best_params)][1]
    summary = {
        "n_combinations": len(table),
        "sharpe_median": float(np.median(sharpes)),
        "sharpe_p10": float(np.percentile(sharpes, 10)),
        "sharpe_p90": float(np.percentile(sharpes, 90)),
        "sharpe_best": float(sharpes.max()),
        "frac_beating_benchmark_sharpe": float((sharpes > benchmark_sharpe).mean()),
        "benchmark_sharpe": benchmark_sharpe,
        "deflated_sharpe_best": deflated_sharpe_ratio(
            best_res.returns.loc[start:end], sharpes, config.periods_per_year
        ),
    }
    return table, summary
