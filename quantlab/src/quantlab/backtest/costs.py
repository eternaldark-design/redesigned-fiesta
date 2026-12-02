"""Modelos de costos de transacción más realistas que una tasa fija.

Costo de operar una fracción |Δw| del capital en el activo i, en la barra t:

    tasa_i(t) = comisión + medio_spread_i + k · σ_i(t-1)
    costo_USD = max(comisión_mínima, comisión · monto) + (tasa_i(t) − comisión) · monto
    con monto = |Δw_i| · capital(t-1)

* σ_i(t-1) es la volatilidad diaria estimada con datos hasta la barra anterior
  (causal). Modela que el deslizamiento crece cuando el mercado está agitado.
* La comisión mínima por operación en USD castiga a las cuentas pequeñas.

IMPORTANTE: los presets son **supuestos ilustrativos**, no tarifas oficiales.
Las comisiones cambian y dependen del nivel de la cuenta, del volumen y de si
la orden es maker o taker. Verifícalas en tu exchange y edita los valores.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


@dataclass
class CostModel:
    name: str
    commission_bps: float
    half_spread_bps: float  # medio spread por defecto
    vol_slippage_coef: float = 0.0  # bps extra por cada bp de volatilidad diaria
    min_fee_usd: float = 0.0
    asset_half_spread_bps: dict[str, float] = field(default_factory=dict)
    default_daily_vol: float = 0.05  # se usa mientras no hay historia para estimar σ (conservador)
    description: str = ""

    def entry_rate(self, asset: str) -> float:
        """Costo por unidad operada sin el término de volatilidad (para benchmarks)."""
        hs = self.asset_half_spread_bps.get(asset, self.half_spread_bps)
        return (self.commission_bps + hs) / 1e4

    def rates(self, prices: pd.DataFrame, vol_lookback: int = 30) -> pd.DataFrame:
        """Tasa de costo por activo y barra (fracción del monto operado). Solo usa datos pasados."""
        rets = prices.pct_change(fill_method=None)
        sigma = rets.rolling(vol_lookback, min_periods=vol_lookback).std().shift(1)
        sigma = sigma.fillna(self.default_daily_vol)
        hs = pd.Series(
            {c: self.asset_half_spread_bps.get(c, self.half_spread_bps) for c in prices.columns}, dtype=float
        )
        bps = self.commission_bps + hs + self.vol_slippage_coef * sigma * 1e4
        return bps / 1e4


    def current_rates(self, prices: pd.DataFrame, vol_lookback: int = 30) -> pd.Series:
        """Tasa para operar AHORA, al cierre de la última barra (σ con datos hasta esa barra).

        Equivale a la fila siguiente de ``rates``; la usa el paper trading.
        """
        window = prices.pct_change(fill_method=None).tail(vol_lookback)
        sigma = window.std().where(window.count() == vol_lookback).fillna(self.default_daily_vol)
        hs = pd.Series({c: self.asset_half_spread_bps.get(c, self.half_spread_bps) for c in prices.columns})
        return (self.commission_bps + hs + self.vol_slippage_coef * sigma * 1e4) / 1e4


# --------------------------------------------------------------------------
# Presets (SUPUESTOS editables; verificar con el exchange real)
# --------------------------------------------------------------------------

COST_PRESETS: dict[str, CostModel] = {
    "flat_phase1": CostModel(
        name="flat_phase1",
        commission_bps=10,
        half_spread_bps=10,
        description="El supuesto de la fase 1: 10 bps de comisión + 10 bps de deslizamiento fijo.",
    ),
    "global_exchange_taker": CostModel(
        name="global_exchange_taker",
        commission_bps=10,
        half_spread_bps=5,
        asset_half_spread_bps={"BTC-USD": 1, "ETH-USD": 2},
        vol_slippage_coef=0.03,
        min_fee_usd=0.0,
        description=(
            "Exchange internacional grande, órdenes taker, nivel minorista básico. Spread muy angosto en "
            "BTC/ETH y más ancho en altcoins; el deslizamiento crece con la volatilidad."
        ),
    ),
    "local_broker_retail": CostModel(
        name="local_broker_retail",
        commission_bps=50,
        half_spread_bps=50,
        vol_slippage_coef=0.05,
        min_fee_usd=1.0,
        description=(
            "App o bróker minorista con precio 'todo incluido' (spread amplio de ~1 % ida y vuelta por lado) "
            "y comisión mínima de USD 1. Representa plataformas de compra simple."
        ),
    ),
}


def apply_costs(
    trade_sizes: pd.DataFrame,
    gross_ret: pd.Series,
    rates: pd.DataFrame,
    initial_capital: float,
    min_fee_usd: float = 0.0,
    commission_rate: float = 0.0,
) -> tuple[pd.Series, pd.Series, pd.Series]:
    """Devuelve (costos como fracción del capital, retornos netos, equity).

    Sin comisión mínima es vectorizado. Con comisión mínima hace falta conocer el
    capital en USD de cada día, así que recorre el tiempo con un bucle (O(T·N)).
    El mínimo se aplica solo a la parte de comisión; spread y deslizamiento se suman aparte.
    """
    cost_frac = (trade_sizes.abs() * rates.reindex_like(trade_sizes)).fillna(0.0)
    if min_fee_usd <= 0:
        costs = cost_frac.sum(axis=1)
        net = gross_ret - costs
        equity = initial_capital * (1 + net).cumprod()
        return costs, net, equity

    traded = (trade_sizes.abs() > 1e-9).to_numpy()
    cf = cost_frac.to_numpy()
    comm_frac = (trade_sizes.abs() * commission_rate).fillna(0.0).to_numpy()
    g = gross_ret.to_numpy()
    n = len(g)
    costs = np.zeros(n)
    net = np.zeros(n)
    eq = np.zeros(n)
    prev = initial_capital
    for t in range(n):
        comm_usd = np.maximum(comm_frac[t] * prev, min_fee_usd)
        usd = np.where(traded[t], comm_usd + (cf[t] - comm_frac[t]) * prev, 0.0)
        costs[t] = usd.sum() / prev if prev > 0 else 0.0
        net[t] = g[t] - costs[t]
        prev = max(prev * (1 + net[t]), 0.0)
        eq[t] = prev
    idx = gross_ret.index
    return pd.Series(costs, idx), pd.Series(net, idx), pd.Series(eq, idx)
