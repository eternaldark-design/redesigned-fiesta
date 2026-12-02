"""Ejecución diaria del paper trading (SIMULADO: nunca envía órdenes reales).

Uso:
    python scripts/paper_daily.py --portfolios paper_portfolios.example.json
    python scripts/paper_daily.py --portfolios mis_carteras.json --backfill 90   # simula los últimos 90 días

Qué hace en cada ejecución:
1. Actualiza la caché de precios (``refresh``) para tener la última vela cerrada.
2. Para cada cartera, procesa la nueva vela (idempotente: si ya se procesó, no hace nada).
3. Escribe un resumen de seguimiento paper vs. backtest en ``paper_trading/tracking.json``.

Programación (la vela diaria cripto cierra a las 00:00 UTC = 19:00 en Lima):

* Linux / macOS (crontab -e), todos los días a las 19:15 hora de Lima:
      CRON_TZ=America/Lima
      15 19 * * * cd /ruta/a/quantlab && .venv/bin/python scripts/paper_daily.py --portfolios mis_carteras.json >> paper_trading/cron.log 2>&1

* Windows (Programador de tareas), en una consola:
      schtasks /Create /SC DAILY /ST 19:15 /TN quantlab_paper ^
        /TR "C:\\ruta\\quantlab\\.venv\\Scripts\\python.exe C:\\ruta\\quantlab\\scripts\\paper_daily.py --portfolios C:\\ruta\\mis_carteras.json"
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from quantlab.config import PAPER_DIR
from quantlab.data import load_universe, to_panel
from quantlab.paper.tracking import load_portfolios, tracking_report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--portfolios", required=True)
    ap.add_argument("--start", default="2018-01-01", help="inicio del historial usado para calcular señales")
    ap.add_argument("--backfill", type=int, default=0, help="simular N días pasados, uno por uno")
    ap.add_argument("--no-refresh", action="store_true", help="no descargar velas nuevas (usar la caché)")
    ap.add_argument("--base-dir", default=str(PAPER_DIR))
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.WARNING)
    base = Path(args.base_dir)

    specs = load_portfolios(args.portfolios)
    tickers = sorted({t for s in specs for t in s.tickers})
    data = load_universe(tickers, start=args.start, refresh=not args.no_refresh)
    summary = []
    for spec in specs:
        missing = [t for t in spec.tickers if t not in data]
        if missing:
            print(f"[{spec.name}] faltan datos de {missing}; se omite")
            continue
        prices = to_panel({t: data[t] for t in spec.tickers}).dropna(how="all")
        trader = spec.trader(base)
        bars = range(len(prices) - args.backfill, len(prices) + 1) if args.backfill else [len(prices)]
        for end in bars:
            out = trader.step(prices.iloc[:end])
        print(f"[{spec.name}] {json.dumps(out, default=str)}")
        summary.append(tracking_report(spec, prices, base))

    base.mkdir(parents=True, exist_ok=True)
    (base / "tracking.json").write_text(json.dumps(summary, indent=2))
    print("\nSeguimiento paper vs. backtest:")
    for s in summary:
        if s["status"] == "ok":
            print(f"  {s['name']}: paper USD {s['paper_equity']:,.2f} | backtest USD {s['backtest_equity']:,.2f} | "
                  f"diferencia máx {s['max_abs_tracking_diff']:.2%}")
        else:
            print(f"  {s['name']}: {s['status']}")
    print("\nMODO PAPER: ninguna orden real fue enviada.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
