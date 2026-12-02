"""Exporta los datos que empaqueta la app Android (assets/www/data) y los casos 'golden'.

Uso:
    python scripts/export_app_data.py            # usa la caché local (reproducible)
    python scripts/export_app_data.py --refresh  # actualiza precios antes de exportar

Archivos generados:
    android/app/src/main/assets/www/data/prices.js     precios diarios (BTC, ETH y 8 monedas del laboratorio QAOA)
    android/app/src/main/assets/www/data/ohlc.js       velas OHLCV de BTC y ETH
    android/app/src/main/assets/www/data/results.js    cifras y series resumidas de las fases 1 y 2
    android/tests/golden.json                          resultados del motor Python para validar el motor JS
"""

from __future__ import annotations

import argparse
import json
import sys
import warnings
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from quantlab.backtest import BacktestConfig, buy_and_hold, run_backtest
from quantlab.backtest.validation import walk_forward
from quantlab.config import DEFAULT_CRYPTO_UNIVERSE, PROJECT_ROOT, REPORTS_DIR
from quantlab.data import TOP20_2018_01, apply_delisting, load_universe, mask_prices, point_in_time_eligibility, to_panel
from quantlab.strategies import AlwaysLong, MovingAverageCross, SpectralInterference, VariationalPortfolio

START = "2018-01-01"
APP_DIR = PROJECT_ROOT / "android"
ASSETS = APP_DIR / "app" / "src" / "main" / "assets" / "www" / "data"
LAB_COINS = ["BTC-USD", "ETH-USD", "XRP-USD", "LTC-USD", "ADA-USD", "EOS-USD", "NEO-USD", "XEM-USD"]
SIM_COINS = ["BTC-USD", "ETH-USD"]
NAMES = {"BTC-USD": "Bitcoin", "ETH-USD": "Ethereum", "XRP-USD": "XRP", "LTC-USD": "Litecoin",
         "ADA-USD": "Cardano", "EOS-USD": "EOS", "NEO-USD": "NEO", "XEM-USD": "NEM"}


def r6(x):
    return None if x is None or (isinstance(x, float) and not np.isfinite(x)) else float(round(x, 6))


def nn(series) -> list:
    return [None if not np.isfinite(x) else float(x) for x in series]


def write_js(path: Path, var: str, obj) -> None:
    """El WebView carga los datos como <script> (fetch de archivos locales no está permitido)."""
    body = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), default=str)
    path.write_text(f"window.{var}={body};\n", encoding="utf-8")


def weekly(series: dict[str, pd.Series], start=None) -> dict:
    """Series submuestreadas semanalmente (para gráficos ligeros en el teléfono), base 10,000."""
    df = pd.concat(series, axis=1).loc[start:].dropna(how="all").ffill()
    df = df / df.iloc[0] * 10_000
    w = df.iloc[::7]
    if w.index[-1] != df.index[-1]:
        w = pd.concat([w, df.iloc[[-1]]])
    return {"dates": [d.strftime("%Y-%m-%d") for d in w.index],
            "series": {k: [r6(v) for v in w[k].round(2)] for k in w.columns}}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--skip-series", action="store_true", help="no recalcular series de resultados (rápido)")
    args = ap.parse_args(argv)
    warnings.filterwarnings("ignore")
    ASSETS.mkdir(parents=True, exist_ok=True)
    (APP_DIR / "tests").mkdir(parents=True, exist_ok=True)

    tickers = sorted(set(LAB_COINS) | set(SIM_COINS) | set(TOP20_2018_01) | set(DEFAULT_CRYPTO_UNIVERSE))
    data = load_universe(tickers, start=START, refresh=args.refresh)
    close = to_panel(data, "close").loc[START:]
    volume = to_panel(data, "volume").loc[START:]
    meta_path = Path(REPORTS_DIR).parent / "data" / "cache" / "BTC-USD_1d.meta.json"
    downloaded = json.loads(meta_path.read_text())["downloaded_at_utc"] if meta_path.exists() else ""

    # ------------------------------------------------------------ precios
    px = close[sorted(set(LAB_COINS) | set(SIM_COINS))].dropna()
    prices = {
        "source": "HISTÓRICO REAL: Yahoo Finance (yfinance, diario, cierre 00:00 UTC, ajustado)",
        "downloaded_at_utc": downloaded,
        "dates": [d.strftime("%Y-%m-%d") for d in px.index],
        "series": {c: [float(f"{v:.8g}") for v in px[c]] for c in px.columns},
        "sim_assets": SIM_COINS,
        "lab_assets": LAB_COINS,
    }
    write_js(ASSETS / "prices.js", "QL_PRICES", prices)

    # ------------------------------------------------------------ velas OHLCV (gráfico, clases y práctica)
    ohlc = {"source": prices["source"], "dates": prices["dates"], "assets": {}, "names": NAMES}
    for asset in LAB_COINS:
        df = data[asset].reindex(px.index)
        o, h, l, c, v = (df[k].to_numpy() for k in ("open", "high", "low", "close", "volume"))
        c = np.array(prices["series"][asset])  # exactamente el mismo cierre que usa el motor
        o = np.array([float(f"{x:.8g}") for x in o])
        # Corrige velas inconsistentes de la fuente (máximo < apertura/cierre, etc.) y lo informa
        h_fix = np.maximum.reduce([np.array([float(f"{x:.8g}") for x in h]), o, c])
        l_fix = np.minimum.reduce([np.array([float(f"{x:.8g}") for x in l]), o, c])
        n_fixed = int(((h_fix != np.array([float(f"{x:.8g}") for x in h])) | (l_fix != np.array([float(f"{x:.8g}") for x in l]))).sum())
        ohlc["assets"][asset] = {"o": o.tolist(), "h": h_fix.tolist(), "l": l_fix.tolist(), "c": c.tolist(),
                                 "v": [int(round(x)) for x in v], "fixed_candles": n_fixed}
    write_js(ASSETS / "ohlc.js", "QL_OHLC", ohlc)

    # ------------------------------------------------------------ golden (motor JS == motor Python)
    golden = []
    for asset in SIM_COINS:
        # Exactamente los precios que ve la app (redondeados a 8 cifras)
        p = pd.DataFrame({asset: prices["series"][asset]}, index=pd.to_datetime(prices["dates"]))
        cases = [
            ("ma_cross", {"fast": 10, "slow": 50}, "global_exchange_taker"),
            ("ma_cross", {"fast": 20, "slow": 100}, None),
            ("spectral", {"periods": [20, 40, 80], "memory": 3.0, "entry_threshold": 0.0, "trend_filter": False}, "flat_phase1"),
            ("spectral", {"periods": [7, 14, 28], "memory": 1.5, "entry_threshold": 0.25, "trend_filter": True}, "local_broker_retail"),
            ("always_long", {}, "local_broker_retail"),
        ]
        for strat, params, cost in cases:
            if strat == "ma_cross":
                s = MovingAverageCross(**params)
            elif strat == "spectral":
                s = SpectralInterference(**{**params, "periods": tuple(params["periods"])})
            else:
                s = AlwaysLong()
            cfg = BacktestConfig(cost_model=cost)
            sig = s.generate_signals(p)
            res = run_backtest(p, sig, cfg)
            m = res.metrics("2024-09-08")
            golden.append({"asset": asset, "strategy": strat, "params": params, "cost_model": cost,
                           "signals": [int(v) for v in sig.iloc[:, 0]], "equity": [float(v) for v in res.equity],
                           "n_trades": res.n_trades, "metrics_test": {k: m.get(k) for k in
                           ("cagr", "sharpe", "max_drawdown", "n_trades", "exposure_time", "ann_vol", "total_return")}})
        for cost in (None, "local_broker_retail"):
            bh = buy_and_hold(p, BacktestConfig(cost_model=cost))
            golden.append({"asset": asset, "strategy": "buy_and_hold", "params": {}, "cost_model": cost,
                           "equity": [float(v) for v in bh.equity], "n_trades": bh.n_trades})
    # Indicadores de referencia calculados con pandas (para validar los del JS)
    for asset in SIM_COINS:
        cl = pd.Series(prices["series"][asset])
        delta = cl.diff()
        gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
        loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
        rsi = 100 - 100 / (1 + gain / loss)
        golden.append({"asset": asset, "strategy": "indicators",
                       "sma20": [None if not np.isfinite(x) else float(x) for x in cl.rolling(20).mean()],
                       "ema20": [float(x) for x in cl.ewm(span=20, adjust=False).mean()],
                       "rsi14": [None if not np.isfinite(x) else float(x) for x in rsi],
                       "bb_upper": nn(cl.rolling(20).mean() + 2 * cl.rolling(20).std(ddof=0)),
                       "bb_lower": nn(cl.rolling(20).mean() - 2 * cl.rolling(20).std(ddof=0)),
                       "macd": nn(cl.ewm(span=12, adjust=False).mean() - cl.ewm(span=26, adjust=False).mean()),
                       "macd_signal": nn((cl.ewm(span=12, adjust=False).mean() - cl.ewm(span=26, adjust=False).mean()).ewm(span=9, adjust=False).mean())})
    (APP_DIR / "tests" / "golden.json").write_text(json.dumps(golden))

    # ------------------------------------------------------------ resultados (cifras curadas + series)
    p1 = json.loads((REPORTS_DIR / "example" / "results.json").read_text())
    p2 = json.loads((REPORTS_DIR / "phase2" / "results.json").read_text())
    results = {"phase1": {k: p1[k] for k in ("periods", "split_table", "walk_forward", "walk_forward_psr", "robustness",
                                              "portfolio", "dsr_train", "ma_best_params", "spectral_best_params")},
               "phase2": {k: p2[k] for k in ("cost_sensitivity", "walk_forward_bootstrap", "pbo", "pen", "survivorship",
                                              "cost_presets")},
               "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    if not args.skip_series:
        cfg = BacktestConfig(cost_model="global_exchange_taker")
        btc = close[["BTC-USD"]].dropna()
        bh = buy_and_hold(btc, cfg)
        al = run_backtest(btc, AlwaysLong().generate_signals(btc), cfg)
        wf_ma = walk_forward(MovingAverageCross(), {"fast": [10, 20, 50], "slow": [50, 100, 200]}, btc, cfg, 730, 180)
        wf_sp = walk_forward(SpectralInterference(), {
            "periods": [(7.0, 14.0, 28.0), (10.0, 20.0, 40.0), (20.0, 40.0, 80.0)], "memory": [1.5, 3.0],
            "entry_threshold": [0.0, 0.25], "trend_filter": [False, True]}, btc, cfg, 730, 180)
        results["series_walk_forward"] = weekly({
            "Comprar y mantener": bh.equity, "Siempre largo + vol-target": al.equity,
            "Cruce de medias (WF)": wf_ma.result.equity, "Interferencia espectral (WF)": wf_sp.result.equity,
        }, wf_ma.oos_start)

        pit = apply_delisting(close[[t for t in TOP20_2018_01 if t in close]])
        surv = close[DEFAULT_CRYPTO_UNIVERSE]
        elig = point_in_time_eligibility(pit, volume[pit.columns], min_history=90, top_n=10, volume_window=30)
        vp = dict(lookback=90, rebalance_every=30, n_select=3, risk_aversion=1.0)
        res_b = run_backtest(pit, VariationalPortfolio(**vp, solver="brute").generate_signals(mask_prices(pit, elig)), cfg)
        res_q = run_backtest(pit, VariationalPortfolio(**vp, solver="qaoa", qaoa_p=2, seed=0).generate_signals(
            mask_prices(pit, elig)), cfg)
        ps = pit.index[90]
        results["series_survivorship"] = weekly({
            "Igual peso supervivientes de hoy": buy_and_hold(surv, cfg).equity,
            "Igual peso top 20 de 2018": buy_and_hold(pit, cfg).equity,
            "BTC comprar y mantener": buy_and_hold(close[["BTC-USD"]], cfg).equity,
            "Cartera fuerza bruta": res_b.equity,
            "Cartera QAOA simulado": res_q.equity,
        }, ps)
    write_js(ASSETS / "results.js", "QL_RESULTS", results)

    for f in sorted(ASSETS.glob("*.js")) + [APP_DIR / "tests" / "golden.json"]:
        print(f"{f.relative_to(PROJECT_ROOT)}: {f.stat().st_size / 1024:.0f} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
