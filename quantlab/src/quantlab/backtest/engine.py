"""Motor de backtesting vectorizado.

Convenciones de tiempo (clave para no tener look-ahead):

* ``prices`` es un panel de cierres (fechas x activos).
* ``signals[t]`` es la decisión tomada con información disponible **hasta el
  cierre de t inclusive**. Valores en [-1, 1]: +1 = largo completo, 0 = fuera,
  -1 = corto. Para carteras se aceptan pesos (p. ej. 1/K por activo).
* Esa decisión se ejecuta con ``execution_lag`` barras de retraso (mínimo 1).
  El peso que se mantiene durante el retorno de la barra t es ``target[t - lag]``.
  Con lag = 1 y cripto (24/7) eso equivale a operar al cierre de t y ganar el
  retorno de t a t+1. Cerrar en el mismo precio que generó la señal es una
  pequeña idealización; el deslizamiento busca cubrirla.

Costos: cada unidad de rotación (|Δpeso| sobre el capital) paga
``commission_bps + slippage_bps``. La rotación se mide frente al peso **ya
desplazado por el movimiento del precio** (drift), así que mantener un peso
constante distinto de 0 o 1 también genera costos de rebalanceo.

Tamaño de posición por volatilidad (``sizing="vol_target"``):

    w_i(t) = s_i(t) * min(max_leverage, target_vol / sigma_i(t))

donde sigma_i(t) es la desviación estándar anualizada de los retornos de las
últimas ``vol_lookback`` barras hasta t inclusive (solo usa el pasado). Después,
si la exposición bruta sum|w_i| supera ``max_gross_leverage``, todos los pesos
se escalan hacia abajo.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

from quantlab.backtest.costs import COST_PRESETS, CostModel, apply_costs
from quantlab.config import CRYPTO_PERIODS_PER_YEAR


@dataclass
class BacktestConfig:
    initial_capital: float = 10_000.0
    commission_bps: float = 10.0  # 0.10 % por lado, típico de exchange cripto minorista
    slippage_bps: float = 10.0  # 0.10 % de deslizamiento supuesto
    execution_lag: int = 1
    sizing: str = "vol_target"  # "vol_target" o "none"
    target_vol: float = 0.40  # volatilidad anual objetivo por activo
    vol_lookback: int = 30
    max_leverage: float = 1.0  # tope por activo en el escalado por volatilidad
    max_gross_leverage: float = 1.0  # sin apalancamiento por defecto
    allow_short: bool = False
    rebalance_band: float = 0.0  # 0 = motor vectorizado; >0 = no operar si |Δw| < banda
    periods_per_year: int = CRYPTO_PERIODS_PER_YEAR
    # Si se define, reemplaza a commission_bps/slippage_bps. Puede ser un CostModel o el nombre de un preset.
    cost_model: CostModel | str | None = None

    def __post_init__(self):
        if isinstance(self.cost_model, str):
            self.cost_model = COST_PRESETS[self.cost_model]

    @property
    def cost_rate(self) -> float:
        """Tasa fija por unidad operada (la usada cuando no hay cost_model)."""
        return (self.commission_bps + self.slippage_bps) / 1e4

    def entry_rate(self, asset: str) -> float:
        return self.cost_model.entry_rate(asset) if self.cost_model else self.cost_rate

    @property
    def min_fee_usd(self) -> float:
        return self.cost_model.min_fee_usd if self.cost_model else 0.0

    def cost_rates(self, prices: pd.DataFrame) -> pd.DataFrame:
        """Tasa de costo por activo y barra (fracción del monto operado)."""
        if self.cost_model is None:
            return pd.DataFrame(self.cost_rate, index=prices.index, columns=prices.columns)
        return self.cost_model.rates(prices, self.vol_lookback)

    def to_dict(self) -> dict:
        d = asdict(self)
        if self.cost_model is not None:
            d["cost_model"] = self.cost_model.name
        return d


@dataclass
class BacktestResult:
    name: str
    returns: pd.Series  # retorno neto por barra
    gross_returns: pd.Series  # retorno antes de costos
    equity: pd.Series
    weights: pd.DataFrame  # pesos mantenidos durante cada barra
    target_weights: pd.DataFrame  # pesos objetivo decididos al cierre de cada barra
    turnover: pd.Series
    costs: pd.Series
    trades: pd.DataFrame  # una fila por (fecha, activo) con operación
    config: BacktestConfig = field(repr=False)
    data_source: str = ""

    @property
    def n_trades(self) -> int:
        return int(len(self.trades))

    def metrics(self, start=None, end=None) -> dict:
        from quantlab.backtest.metrics import performance_metrics

        r = self.returns.loc[start:end]
        w = self.weights.loc[start:end]
        tr = self.trades
        if start is not None:
            tr = tr[tr["date"] >= pd.Timestamp(start)]
        if end is not None:
            tr = tr[tr["date"] <= pd.Timestamp(end)]
        return performance_metrics(
            r,
            periods_per_year=self.config.periods_per_year,
            weights=w,
            n_trades=len(tr),
            turnover=self.turnover.loc[start:end],
        )


def asset_returns(prices: pd.DataFrame) -> pd.DataFrame:
    """Retornos simples por barra. Si falta el precio (activo aún no listado), el retorno es 0."""
    return prices.pct_change(fill_method=None).fillna(0.0)


def compute_target_weights(signals: pd.DataFrame, prices: pd.DataFrame, config: BacktestConfig) -> pd.DataFrame:
    """Convierte señales en pesos objetivo según el esquema de tamaño de posición.

    Es puramente causal: el peso en t solo usa señales y retornos hasta t.
    """
    sig = signals.reindex(index=prices.index, columns=prices.columns).fillna(0.0).astype(float)
    lower = -1.0 if config.allow_short else 0.0
    sig = sig.clip(lower=lower, upper=1.0)
    # Sin precio válido en t no se puede abrir posición
    sig = sig.where(prices.notna(), 0.0)

    if config.sizing == "none":
        w = sig
    elif config.sizing == "vol_target":
        rets = prices.pct_change(fill_method=None)
        vol = rets.rolling(config.vol_lookback, min_periods=config.vol_lookback).std() * np.sqrt(
            config.periods_per_year
        )
        scale = (config.target_vol / vol).clip(upper=config.max_leverage)
        w = (sig * scale).fillna(0.0)  # sin historia suficiente de volatilidad: peso 0
    else:
        raise ValueError(f"sizing desconocido: {config.sizing}")

    gross = w.abs().sum(axis=1)
    factor = (config.max_gross_leverage / gross).where(gross > config.max_gross_leverage, 1.0)
    return w.mul(factor, axis=0)


def _apply_band(target: pd.DataFrame, rets: pd.DataFrame, lag: int, band: float) -> pd.DataFrame:
    """Ruta con bucle: solo rebalancea un activo si |objetivo - peso_actual| > banda.

    El peso actual incluye el desplazamiento por precio. Devuelve los pesos mantenidos.
    """
    tgt = target.shift(lag).fillna(0.0).to_numpy()
    r = rets.to_numpy()
    held = np.zeros_like(tgt)
    current = np.zeros(tgt.shape[1])  # peso al inicio de la barra (tras drift de la anterior)
    for t in range(tgt.shape[0]):
        diff = tgt[t] - current
        trade_mask = np.abs(diff) > band
        # Cerrar por completo siempre se permite (evita quedarse con migajas)
        trade_mask |= (tgt[t] == 0) & (current != 0)
        current = np.where(trade_mask, tgt[t], current)
        held[t] = current
        port = float(np.dot(current, r[t]))
        current = current * (1 + r[t]) / (1 + port) if (1 + port) != 0 else current
    return pd.DataFrame(held, index=target.index, columns=target.columns)


def run_backtest(
    prices: pd.DataFrame,
    signals: pd.DataFrame,
    config: BacktestConfig | None = None,
    name: str = "strategy",
) -> BacktestResult:
    """Ejecuta el backtest. Devuelve retornos netos, equity, pesos, costos y operaciones."""
    config = config or BacktestConfig()
    if config.execution_lag < 1:
        raise ValueError("execution_lag debe ser >= 1: operar en la misma barra de la señal es look-ahead.")
    if isinstance(prices, pd.Series):
        prices = prices.to_frame()
    if isinstance(signals, pd.Series):
        signals = signals.to_frame(prices.columns[0])

    rets = asset_returns(prices)
    target = compute_target_weights(signals, prices, config)

    if config.rebalance_band > 0:
        held = _apply_band(target, rets, config.execution_lag, config.rebalance_band)
    else:
        held = target.shift(config.execution_lag).fillna(0.0)

    gross_ret = (held * rets).sum(axis=1)
    # Peso al final de cada barra tras el movimiento del precio (antes del próximo trade)
    denom = (1.0 + gross_ret).replace(0.0, np.nan)
    drifted = (held * (1.0 + rets)).div(denom, axis=0).fillna(0.0)
    pre_trade = drifted.shift(1).fillna(0.0)
    trade_sizes = held - pre_trade
    turnover = trade_sizes.abs().sum(axis=1)
    costs, net_ret, equity = apply_costs(
        trade_sizes,
        gross_ret,
        config.cost_rates(prices),
        config.initial_capital,
        config.min_fee_usd,
        commission_rate=(config.cost_model.commission_bps / 1e4) if config.cost_model else 0.0,
    )

    stacked = trade_sizes.stack()
    stacked = stacked[stacked.abs() > 1e-9]
    trades = stacked.rename("delta_weight").reset_index()
    trades.columns = ["date", "asset", "delta_weight"]

    return BacktestResult(
        name=name,
        returns=net_ret.rename(name),
        gross_returns=gross_ret.rename(name),
        equity=equity.rename(name),
        weights=held,
        target_weights=target,
        turnover=turnover,
        costs=costs,
        trades=trades,
        config=config,
        data_source=prices.attrs.get("source", ""),
    )


def buy_and_hold(
    prices: pd.DataFrame,
    config: BacktestConfig | None = None,
    name: str = "buy_and_hold",
    weights: dict[str, float] | None = None,
) -> BacktestResult:
    """Benchmark de comprar y mantener **sin rebalanceo**: unidades fijas, pesos libres.

    Compra al cierre de la primera barra en que hay precio para todos los activos,
    paga el costo de entrada una sola vez y no vuelve a operar.
    """
    config = config or BacktestConfig()
    if isinstance(prices, pd.Series):
        prices = prices.to_frame()
    cols = list(prices.columns)
    w0 = pd.Series(weights if weights else {c: 1.0 / len(cols) for c in cols}).reindex(cols).fillna(0.0)
    valid = prices.dropna()
    if valid.empty:
        raise ValueError("No hay ninguna fecha con precio para todos los activos")
    t0 = valid.index[0]
    p = prices.loc[t0:].ffill()
    entry_cost = sum(
        config.entry_rate(c) * abs(w) * config.initial_capital
        + (max(0.0, config.min_fee_usd - (config.cost_model.commission_bps / 1e4 if config.cost_model else 0.0)
               * abs(w) * config.initial_capital) if w != 0 else 0.0)
        for c, w in w0.items()
    )
    capital_after_cost = config.initial_capital - entry_cost
    units = capital_after_cost * w0 / p.iloc[0]
    invested = (p * units).sum(axis=1)
    cash = capital_after_cost * (1 - w0.sum())
    equity = (invested + cash).reindex(prices.index)
    equity = equity.fillna(config.initial_capital)
    net_ret = equity.pct_change().fillna(0.0)
    # El costo de entrada debe aparecer en los retornos (si no, las métricas del benchmark lo omiten)
    net_ret.loc[t0] = equity.loc[t0] / config.initial_capital - 1.0
    held = (p * units).div(invested + cash, axis=0).reindex(prices.index).fillna(0.0)
    # El peso "mantenido" durante la barra t es el que había al cierre de t-1
    held = held.shift(1).fillna(0.0)
    turnover = pd.Series(0.0, index=prices.index)
    turnover.loc[t0] = w0.abs().sum()
    trades = pd.DataFrame(
        {"date": [t0] * len(cols), "asset": cols, "delta_weight": w0.to_numpy()}
    )
    trades = trades[trades["delta_weight"].abs() > 0]
    return BacktestResult(
        name=name,
        returns=net_ret.rename(name),
        gross_returns=net_ret.rename(name),
        equity=equity.rename(name),
        weights=held,
        target_weights=held,
        turnover=turnover,
        costs=pd.Series(entry_cost / config.initial_capital, index=[t0]).reindex(prices.index).fillna(0.0),
        trades=trades,
        config=config,
        data_source=prices.attrs.get("source", ""),
    )
