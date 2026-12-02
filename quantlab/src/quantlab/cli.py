"""Línea de comandos mínima.

    quantlab download BTC-USD ETH-USD --start 2018-01-01 [--refresh]
    quantlab backtest --strategy ma_cross --tickers BTC-USD [--params '{"fast":20,"slow":100}']
    quantlab paper --strategy ma_cross --tickers BTC-USD [--refresh]
"""

from __future__ import annotations

import argparse
import json
import logging

import pandas as pd

from quantlab.backtest import BacktestConfig, buy_and_hold, compare_to_benchmark, run_backtest
from quantlab.config import REPORTS_DIR
from quantlab.data import load_universe, to_panel
from quantlab.reports import DISCLAIMER, HtmlReport, plot_drawdown, plot_equity, save_fig
from quantlab.strategies import STRATEGIES


def _build_strategy(name: str, params: str | None):
    cls = STRATEGIES[name]
    kwargs = json.loads(params) if params else {}
    if "periods" in kwargs:
        kwargs["periods"] = tuple(kwargs["periods"])
    return cls(**kwargs)


def _panel(args) -> pd.DataFrame:
    data = load_universe(args.tickers, start=args.start, refresh=getattr(args, "refresh", False))
    if not data:
        raise SystemExit("No se pudo cargar ningún ticker.")
    return to_panel(data)


def cmd_download(args):
    data = load_universe(args.tickers, start=args.start, refresh=args.refresh)
    for t, df in data.items():
        print(f"{t}: {len(df)} velas, {df.index.min().date()} -> {df.index.max().date()}")


def cmd_backtest(args):
    prices = _panel(args)
    cfg = BacktestConfig(initial_capital=args.capital, commission_bps=args.commission_bps, slippage_bps=args.slippage_bps)
    strat = _build_strategy(args.strategy, args.params)
    res = run_backtest(prices, strat.generate_signals(prices), cfg, name=strat.label())
    bh = buy_and_hold(prices, cfg, name="Comprar y mantener")
    table = pd.DataFrame({res.name: res.metrics(), bh.name: bh.metrics()}).T
    print(table[["total_return", "cagr", "ann_vol", "sharpe", "max_drawdown", "n_trades", "exposure_time"]].to_string())
    print(json.dumps(compare_to_benchmark(res.returns, bh.returns), indent=2))
    out = REPORTS_DIR / f"backtest_{args.strategy}"
    eq = {res.name: res.equity, bh.name: bh.equity}
    rep = HtmlReport(f"Backtest {strat.label()}", prices.attrs.get("source", ""))
    rep.image(save_fig(plot_equity(eq, {bh.name}), out / "equity.png"), "Curva de capital")
    rep.image(save_fig(plot_drawdown(eq, {bh.name}), out / "drawdown.png"), "Drawdown")
    rep.table(table, "Métricas (netas de costos)")
    print("Reporte:", rep.save(out / "report.html"))
    print("\n" + DISCLAIMER)


def cmd_paper(args):
    from quantlab.paper import PaperTrader

    prices = _panel(args)
    cfg = BacktestConfig(initial_capital=args.capital)
    trader = PaperTrader(_build_strategy(args.strategy, args.params), cfg, name=args.name or args.strategy)
    print(json.dumps(trader.step(prices), indent=2, default=str))
    print(f"Registro: {trader.log_path}  (modo PAPER: ninguna orden real fue enviada)")


def main(argv=None):
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    p = argparse.ArgumentParser(prog="quantlab", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("download")
    d.add_argument("tickers", nargs="+")
    d.add_argument("--start", default="2018-01-01")
    d.add_argument("--refresh", action="store_true")
    d.set_defaults(func=cmd_download)

    for name, func in (("backtest", cmd_backtest), ("paper", cmd_paper)):
        s = sub.add_parser(name)
        s.add_argument("--strategy", choices=list(STRATEGIES), required=True)
        s.add_argument("--tickers", nargs="+", default=["BTC-USD"])
        s.add_argument("--params", help="JSON con parámetros de la estrategia")
        s.add_argument("--start", default="2018-01-01")
        s.add_argument("--capital", type=float, default=10_000)
        s.add_argument("--refresh", action="store_true")
        if name == "backtest":
            s.add_argument("--commission-bps", type=float, default=10)
            s.add_argument("--slippage-bps", type=float, default=10)
        else:
            s.add_argument("--name", help="nombre de la cartera paper (archivo de estado)")
        s.set_defaults(func=func)

    args = p.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
