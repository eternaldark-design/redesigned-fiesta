"""Paper trading: registra señales y operaciones SIMULADAS. Nunca envía órdenes reales.

Flujo de cada ``step``:

1. Calcula la señal con los datos disponibles hasta la última vela cerrada.
2. Convierte la señal en pesos objetivo con el mismo esquema de tamaño que el backtest.
3. Valora la cartera simulada al último cierre y calcula las operaciones
   necesarias para llegar al objetivo.
4. "Llena" las operaciones al último cierre más o menos el deslizamiento,
   descuenta comisión y guarda el estado (JSON) y el registro (JSONL).

En cripto (24/7) operar "al último cierre" equivale a la ejecución con
lag = 1 del backtest: la señal se forma al cierre de t y se opera en ese instante.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from quantlab.backtest.engine import BacktestConfig, compute_target_weights
from quantlab.config import PAPER_DIR
from quantlab.strategies.base import Strategy

MODE_LABEL = "PAPER (simulado, sin órdenes reales)"


@dataclass
class PaperTrader:
    strategy: Strategy
    config: BacktestConfig
    name: str = "default"
    base_dir: Path = PAPER_DIR
    min_trade_value: float = 10.0  # no simular operaciones menores a USD 10

    @property
    def state_path(self) -> Path:
        return Path(self.base_dir) / f"{self.name}_state.json"

    @property
    def log_path(self) -> Path:
        return Path(self.base_dir) / f"{self.name}_log.jsonl"

    def load_state(self) -> dict:
        if self.state_path.exists():
            return json.loads(self.state_path.read_text())
        return {"cash": self.config.initial_capital, "units": {}, "last_bar": None, "created_utc": _now()}

    def _log(self, record: dict) -> None:
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        record = {"timestamp_utc": _now(), "mode": MODE_LABEL, "strategy": self.strategy.label(), **record}
        with self.log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")

    def step(self, prices: pd.DataFrame) -> dict:
        """Procesa la última vela de ``prices``. Es idempotente: no repite una vela ya procesada."""
        prices = prices.dropna(how="all")
        bar = prices.index[-1]
        state = self.load_state()
        if state["last_bar"] is not None and pd.Timestamp(state["last_bar"]) >= bar:
            return {"status": "skipped", "reason": f"vela {bar.date()} ya procesada"}

        signals = self.strategy.generate_signals(prices)
        target_w = compute_target_weights(signals, prices, self.config).iloc[-1]
        last = prices.iloc[-1]
        units = {k: float(v) for k, v in state["units"].items()}
        equity = state["cash"] + sum(units.get(a, 0.0) * float(last[a]) for a in units)

        self._log(
            {
                "type": "signal",
                "bar": str(bar.date()),
                "signal": {a: float(signals.iloc[-1][a]) for a in prices.columns},
                "target_weight": {a: round(float(target_w[a]), 4) for a in prices.columns},
                "equity_before": round(equity, 2),
            }
        )

        fills = []
        cm = self.config.cost_model
        if cm is not None:
            comm = cm.commission_bps / 1e4
            slip_by_asset = cm.current_rates(prices, self.config.vol_lookback) - comm
            min_fee = cm.min_fee_usd
        else:
            comm = self.config.commission_bps / 1e4
            slip_by_asset = pd.Series(self.config.slippage_bps / 1e4, index=prices.columns)
            min_fee = 0.0
        for asset in prices.columns:
            px = float(last[asset])
            if not pd.notna(px):
                continue
            cur_units = units.get(asset, 0.0)
            target_value = float(target_w[asset]) * equity
            delta_value = target_value - cur_units * px
            # Mismo umbral de 'no operar' que el motor (|Δw| <= 1e-9) más el mínimo configurable en USD
            if abs(delta_value) <= max(self.min_trade_value, 1e-9 * equity):
                continue
            side = "BUY" if delta_value > 0 else "SELL"
            slip = float(slip_by_asset[asset])
            fill_px = px * (1 + slip) if side == "BUY" else px * (1 - slip)
            # La cantidad se fija al precio de referencia (así una venta total cierra exactamente la
            # posición); el deslizamiento solo empeora el efectivo pagado o recibido.
            qty = delta_value / px
            fee = max(abs(delta_value) * comm, min_fee)
            units[asset] = cur_units + qty
            state["cash"] -= qty * fill_px + fee
            fill = {
                "type": "simulated_fill",
                "bar": str(bar.date()),
                "asset": asset,
                "side": side,
                "qty": round(qty, 8),
                "ref_price": px,
                "fill_price": round(fill_px, 6),
                "fee": round(fee, 4),
            }
            fills.append(fill)
            self._log(fill)

        state["units"] = units
        state["last_bar"] = str(bar)
        equity_after = state["cash"] + sum(units[a] * float(last[a]) for a in units)
        state["equity"] = round(equity_after, 2)
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(state, indent=2))
        return {"status": "ok", "bar": str(bar.date()), "fills": fills, "equity": state["equity"]}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
