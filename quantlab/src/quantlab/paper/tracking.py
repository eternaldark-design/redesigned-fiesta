"""Carteras de paper trading definidas en JSON y seguimiento paper vs. backtest.

Formato del archivo de carteras (ver ``paper_portfolios.example.json``):

    {"portfolios": [
        {"name": "btc_ma", "strategy": "ma_cross", "params": {"fast": 10, "slow": 50},
         "tickers": ["BTC-USD"], "cost_model": "global_exchange_taker", "capital": 10000}
    ]}

El seguimiento compara la equity registrada por el paper trading con la de un
backtest de la misma estrategia en las mismas fechas. Una divergencia grande
indica un error de implementación (o diferencias de datos) y hay que
investigarla ANTES de confiar en cualquiera de los dos.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from quantlab.backtest.engine import BacktestConfig, run_backtest
from quantlab.paper.paper_trader import PaperTrader
from quantlab.strategies import STRATEGIES


@dataclass
class PortfolioSpec:
    name: str
    strategy: str
    tickers: list[str]
    params: dict = field(default_factory=dict)
    cost_model: str | None = "global_exchange_taker"
    capital: float = 10_000.0

    def build_strategy(self):
        kw = dict(self.params)
        if "periods" in kw:
            kw["periods"] = tuple(kw["periods"])
        return STRATEGIES[self.strategy](**kw)

    def build_config(self) -> BacktestConfig:
        return BacktestConfig(initial_capital=self.capital, cost_model=self.cost_model)

    def trader(self, base_dir: Path, min_trade_value: float = 10.0) -> PaperTrader:
        return PaperTrader(
            self.build_strategy(), self.build_config(), name=self.name, base_dir=base_dir,
            min_trade_value=min_trade_value,
        )


def load_portfolios(path: Path | str) -> list[PortfolioSpec]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [PortfolioSpec(**p) for p in data["portfolios"]]


def paper_equity_history(log_path: Path) -> pd.Series:
    """Equity del paper trading al cierre de cada vela procesada (antes de operar)."""
    rows = []
    if log_path.exists():
        for line in log_path.read_text(encoding="utf-8").splitlines():
            rec = json.loads(line)
            if rec.get("type") == "signal":
                rows.append((pd.Timestamp(rec["bar"]), rec["equity_before"]))
    if not rows:
        return pd.Series(dtype=float, name="paper")
    s = pd.Series(dict(rows), name="paper").sort_index()
    return s[~s.index.duplicated(keep="last")]


def tracking_report(spec: PortfolioSpec, prices: pd.DataFrame, base_dir: Path) -> dict:
    """Compara equity paper vs. backtest desde la primera vela del paper trading."""
    paper = paper_equity_history(Path(base_dir) / f"{spec.name}_log.jsonl")
    if len(paper) < 2:
        return {"name": spec.name, "status": "insuficiente historia de paper trading"}
    start = paper.index[0]
    strat = spec.build_strategy()
    sig = strat.generate_signals(prices)
    sig.loc[:start - pd.Timedelta(days=1)] = 0.0  # el backtest "empieza" el mismo día que el paper
    # El paper empieza a operar en ``start``: se ignoran señales anteriores
    res = run_backtest(prices, sig, spec.build_config(), name="backtest")
    bt = res.equity.reindex(paper.index)
    # equity_before de la vela t = equity del backtest al cierre de t
    diff = paper / bt - 1
    return {
        "name": spec.name,
        "status": "ok",
        "first_bar": str(start.date()),
        "last_bar": str(paper.index[-1].date()),
        "n_bars": int(len(paper)),
        "paper_equity": float(paper.iloc[-1]),
        "backtest_equity": float(bt.iloc[-1]),
        "max_abs_tracking_diff": float(diff.abs().max()),
        "final_tracking_diff": float(diff.iloc[-1]),
    }
