"""Ejemplo completo: ¿aporta algo una estrategia "inspirada en cuántica" frente al benchmark?

Uso:
    python scripts/run_example.py               # datos históricos reales (Yahoo, con caché)
    python scripts/run_example.py --synthetic   # datos SINTÉTICOS etiquetados (sin red)
    python scripts/run_example.py --refresh     # actualiza la caché con las velas más recientes

Salida: reports/example/report.html, PNGs y results.json.

Todo resultado es ILUSTRATIVO e HIPOTÉTICO (backtest). No es una recomendación.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from quantlab.backtest import BacktestConfig, buy_and_hold, compare_to_benchmark, run_backtest
from quantlab.backtest.metrics import probabilistic_sharpe_ratio
from quantlab.backtest.validation import robustness, train_val_test, walk_forward
from quantlab.config import DEFAULT_CRYPTO_UNIVERSE, REPORTS_DIR
from quantlab.data import load_universe, make_synthetic_prices, to_panel
from quantlab.reports import HtmlReport, plot_drawdown, plot_equity, plot_heatmap, save_fig
from quantlab.strategies import AlwaysLong, MovingAverageCross, SpectralInterference, VariationalPortfolio

START = "2018-01-01"
CFG = BacktestConfig(initial_capital=10_000, commission_bps=10, slippage_bps=10, target_vol=0.40)
MA_GRID = {"fast": [10, 20, 50], "slow": [50, 100, 200]}
SPEC_GRID = {
    "periods": [(7.0, 14.0, 28.0), (10.0, 20.0, 40.0), (20.0, 40.0, 80.0)],
    "memory": [1.5, 3.0],
    "entry_threshold": [0.0, 0.25],
    "trend_filter": [False, True],
}
KEY_METRICS = ["total_return", "cagr", "ann_vol", "sharpe", "max_drawdown", "n_trades", "exposure_time"]


def load_data(synthetic: bool, refresh: bool) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Devuelve (panel BTC/ETH, panel universo). Si falla la red, cae a sintético y lo indica."""
    if not synthetic:
        data = load_universe(DEFAULT_CRYPTO_UNIVERSE, start=START, refresh=refresh)
        if "BTC-USD" in data and "ETH-USD" in data:
            universe = to_panel(data)
            universe.attrs["source"] = "HISTÓRICO REAL: Yahoo Finance (yfinance, diario, cierre 00:00 UTC)"
            single = universe[["BTC-USD", "ETH-USD"]].dropna(how="all").copy()
            single.attrs = universe.attrs
            return single, universe
        logging.warning("Sin datos reales: se usan datos SINTÉTICOS etiquetados.")
    universe = make_synthetic_prices(n_days=3200, n_assets=8, seed=7, start=START)
    universe.columns = [f"SYN_{c}" for c in "ABCDEFGH"]
    single = universe[["SYN_A", "SYN_B"]].copy()
    single.attrs = universe.attrs
    return single, universe


def metrics_row(res, start=None, end=None, bench=None) -> dict:
    m = res.metrics(start, end)
    row = {k: m.get(k) for k in KEY_METRICS}
    years = m.get("years") or np.nan
    row["cost_drag_annual"] = float(res.costs.loc[start:end].sum() / years) if years else np.nan
    if bench is not None:
        cmp = compare_to_benchmark(res.returns.loc[start:end], bench.returns.loc[start:end], CFG.periods_per_year)
        row["excess_cagr"] = cmp["excess_cagr"]
        row["correlation"] = cmp["correlation"]
    return row


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--out", default=str(REPORTS_DIR / "example"))
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.WARNING)
    warnings.filterwarnings("ignore", category=RuntimeWarning)
    out = Path(args.out)
    t_start = time.time()

    single, universe = load_data(args.synthetic, args.refresh)
    source = single.attrs["source"]
    main_asset, second_asset = single.columns[0], single.columns[1]
    btc = single[[main_asset]].dropna()
    btc.attrs["source"] = source
    results: dict = {"data_source": source, "config": CFG.to_dict(), "asset": main_asset}

    rep = HtmlReport("Estrategia cuántica vs. benchmark — evaluación ilustrativa", source)
    rep.note(
        "Sesgos a tener presentes: (1) sesgo de supervivencia, porque el universo cripto solo contiene monedas "
        "que siguen existiendo hoy; (2) sobreajuste, porque se probaron varias combinaciones de parámetros "
        "(se reporta el Deflated Sharpe); (3) look-ahead, que el motor evita con retraso de 1 vela y que está "
        "verificado por pruebas unitarias. Costos incluidos: 10 bps de comisión + 10 bps de deslizamiento por lado."
    )

    # ------------------------------------------------------------------ Parte A
    bh = buy_and_hold(btc, CFG, name="Comprar y mantener")
    al = run_backtest(btc, AlwaysLong().generate_signals(btc), CFG, name="Siempre largo + vol-target")

    split_ma = train_val_test(MovingAverageCross(), MA_GRID, btc, CFG)
    split_sp = train_val_test(SpectralInterference(), SPEC_GRID, btc, CFG)
    periods = split_ma.periods
    results["periods"] = {k: [str(a.date()), str(b.date())] for k, (a, b) in periods.items()}

    rows = {}
    for label, res in [
        ("Comprar y mantener", bh),
        ("Siempre largo + vol-target", al),
        (f"Cruce de medias {split_ma.best_params}", split_ma.result),
        (f"Interferencia espectral {split_sp.best_params}", split_sp.result),
    ]:
        for pname, (a, b) in periods.items():
            rows[(label, pname)] = metrics_row(res, a, b, bench=bh)
    split_table = pd.DataFrame(rows).T
    split_table.index.names = ["estrategia", "período"]
    results["split_table"] = json.loads(split_table.reset_index().to_json(orient="records"))
    results["ma_best_params"] = split_ma.best_params
    results["spectral_best_params"] = {k: list(v) if isinstance(v, tuple) else v for k, v in split_sp.best_params.items()}
    results["dsr_train"] = {"ma_cross": split_ma.dsr_train, "spectral": split_sp.dsr_train}
    results["n_trials"] = {"ma_cross": split_ma.n_trials, "spectral": split_sp.n_trials}

    rep.heading(f"A. {main_asset}: entrenamiento / validación / prueba")
    rep.paragraph(
        f"Parámetros elegidos SOLO con el período de entrenamiento "
        f"({periods['train'][0].date()} → {periods['train'][1].date()}) maximizando Sharpe. "
        f"Validación: {periods['validation'][0].date()} → {periods['validation'][1].date()}. "
        f"Prueba (mirada una sola vez): {periods['test'][0].date()} → {periods['test'][1].date()}."
    )
    test_a, test_b = periods["test"]
    eq_test = {
        "Comprar y mantener": bh.equity.loc[test_a:test_b],
        "Siempre largo + vol-target": al.equity.loc[test_a:test_b],
        "Cruce de medias": split_ma.result.equity.loc[test_a:test_b],
        "Interferencia espectral": split_sp.result.equity.loc[test_a:test_b],
    }
    eq_test = {k: v / v.iloc[0] * CFG.initial_capital for k, v in eq_test.items()}
    bench_names = {"Comprar y mantener", "Siempre largo + vol-target"}
    rep.image(save_fig(plot_equity(eq_test, bench_names, "Período de PRUEBA (fuera de muestra), base USD 10,000"), out / "equity_test.png"), "equity prueba")
    rep.image(save_fig(plot_drawdown(eq_test, bench_names, "Drawdown en el período de prueba"), out / "drawdown_test.png"), "drawdown prueba")
    rep.table(split_table, "Métricas por período (netas de costos). excess_cagr es frente a comprar y mantener.")
    rep.paragraph(
        f"Deflated Sharpe en entrenamiento (probabilidad de que el mejor Sharpe no sea producto de la búsqueda): "
        f"cruce de medias = {split_ma.dsr_train:.2f} ({split_ma.n_trials} combinaciones), "
        f"interferencia espectral = {split_sp.dsr_train:.2f} ({split_sp.n_trials} combinaciones). Umbral habitual: 0.95."
    )

    # Walk-forward
    wf_ma = walk_forward(MovingAverageCross(), MA_GRID, btc, CFG, train_bars=730, test_bars=180)
    wf_sp = walk_forward(SpectralInterference(), SPEC_GRID, btc, CFG, train_bars=730, test_bars=180)
    oos = wf_ma.oos_start
    wf_rows = {
        "Comprar y mantener": metrics_row(bh, oos, None, bh),
        "Siempre largo + vol-target": metrics_row(al, oos, None, bh),
        "Cruce de medias (walk-forward)": metrics_row(wf_ma.result, oos, None, bh),
        "Interferencia espectral (walk-forward)": metrics_row(wf_sp.result, oos, None, bh),
    }
    wf_table = pd.DataFrame(wf_rows).T
    results["walk_forward"] = {"oos_start": str(oos.date()), "table": json.loads(wf_table.to_json(orient="index"))}
    results["walk_forward_psr"] = {
        "ma_cross": probabilistic_sharpe_ratio(wf_ma.result.returns.loc[oos:]),
        "spectral": probabilistic_sharpe_ratio(wf_sp.result.returns.loc[oos:]),
        "buy_and_hold": probabilistic_sharpe_ratio(bh.returns.loc[oos:]),
    }
    rep.heading("Walk-forward (ventana de 2 años para optimizar, 6 meses para operar)")
    eq_wf = {k: v.loc[oos:] / v.loc[oos:].iloc[0] * CFG.initial_capital for k, v in {
        "Comprar y mantener": bh.equity, "Siempre largo + vol-target": al.equity,
        "Cruce de medias (WF)": wf_ma.result.equity, "Interferencia espectral (WF)": wf_sp.result.equity}.items()}
    rep.image(save_fig(plot_equity(eq_wf, bench_names, f"Walk-forward fuera de muestra desde {oos.date()}"), out / "equity_walkforward.png"), "equity wf")
    rep.table(wf_table, "Métricas fuera de muestra del walk-forward")
    seg = wf_sp.segments.copy()
    seg["param_periods"] = seg["param_periods"].astype(str)
    rep.table(seg, "Interferencia espectral: parámetros elegidos en cada tramo (¿son estables?)", index=False)

    # Robustez (solo entrenamiento + validación, sin tocar la prueba)
    val_end = periods["validation"][1]
    bh_sharpe = bh.metrics(None, val_end)["sharpe"]
    rob_tbl, rob_sum = robustness(SpectralInterference(), SPEC_GRID, btc, CFG, bh_sharpe, None, val_end)
    rob_ma_tbl, rob_ma_sum = robustness(MovingAverageCross(), MA_GRID, btc, CFG, bh_sharpe, None, val_end)
    results["robustness"] = {"spectral": rob_sum, "ma_cross": rob_ma_sum}
    rep.heading("Robustez de parámetros (entrenamiento + validación)")
    rep.table(pd.DataFrame({"Interferencia espectral": rob_sum, "Cruce de medias": rob_ma_sum}), "Distribución del Sharpe sobre la grilla")
    rep.image(save_fig(plot_heatmap(rob_ma_tbl, "fast", "slow", title="Cruce de medias: Sharpe por (fast, slow)"), out / "heatmap_ma.png"), "heatmap ma")
    rob_tbl_disp = rob_tbl.copy()
    rob_tbl_disp["periods"] = rob_tbl_disp["periods"].astype(str)
    rob_tbl_disp = rob_tbl_disp.drop(columns=["eligible"])
    rep.table(rob_tbl_disp.head(24), "Interferencia espectral: todas las combinaciones ordenadas por Sharpe", index=False)

    # Mismos parámetros en otro activo (prueba fuera de activo)
    eth = single[[second_asset]].dropna()
    eth.attrs["source"] = source
    bh_eth = buy_and_hold(eth, CFG, name="Comprar y mantener")
    sp_eth = run_backtest(eth, SpectralInterference(**split_sp.best_params).generate_signals(eth), CFG)
    ma_eth = run_backtest(eth, MovingAverageCross(**split_ma.best_params).generate_signals(eth), CFG)
    eth_table = pd.DataFrame({
        "Comprar y mantener": metrics_row(bh_eth, test_a, None, bh_eth),
        "Cruce de medias (params de BTC)": metrics_row(ma_eth, test_a, None, bh_eth),
        "Interferencia espectral (params de BTC)": metrics_row(sp_eth, test_a, None, bh_eth),
    }).T
    results["out_of_asset"] = {"asset": second_asset, "table": json.loads(eth_table.to_json(orient="index"))}
    rep.heading(f"Fuera de activo: parámetros elegidos en {main_asset} aplicados a {second_asset} (período de prueba)")
    rep.table(eth_table)

    # ------------------------------------------------------------------ Parte B
    uni = universe.dropna(how="all")
    uni.attrs = universe.attrs
    vp_kw = dict(lookback=90, rebalance_every=30, n_select=3, risk_aversion=1.0)
    qaoa = VariationalPortfolio(**vp_kw, solver="qaoa", qaoa_p=2, seed=0)
    brute = VariationalPortfolio(**vp_kw, solver="brute")
    sig_q = qaoa.generate_signals(uni)
    sig_b = brute.generate_signals(uni)
    res_q = run_backtest(uni, sig_q, CFG, name="Cartera QAOA simulado")
    res_b = run_backtest(uni, sig_b, CFG, name="Cartera fuerza bruta (óptimo exacto)")
    full_cols = [c for c in uni.columns if uni[c].notna().loc[uni.index[90]:].all()]
    ew_bh = buy_and_hold(uni[full_cols].loc[uni.index[90]:], CFG, name="Igual peso comprar y mantener")
    ew_bh_full = ew_bh.returns.reindex(uni.index).fillna(0.0)
    ew_bh.returns = ew_bh_full
    ew_bh.equity = CFG.initial_capital * (1 + ew_bh_full).cumprod()
    btc_bh_u = buy_and_hold(uni[[main_asset]], CFG, name=f"{main_asset} comprar y mantener")
    diag = pd.DataFrame(qaoa.diagnostics)
    agree = float(np.mean([a == b for a, b in zip(
        [tuple(sorted(d["selected"])) for d in qaoa.diagnostics],
        [tuple(sorted(d["selected"])) for d in brute.diagnostics])]))
    port_start = uni.index[90]
    port_rows = {
        "Igual peso comprar y mantener": metrics_row(ew_bh, port_start, None, ew_bh),
        f"{main_asset} comprar y mantener": metrics_row(btc_bh_u, port_start, None, ew_bh),
        "Cartera fuerza bruta": metrics_row(res_b, port_start, None, ew_bh),
        "Cartera QAOA simulado": metrics_row(res_q, port_start, None, ew_bh),
    }
    port_table = pd.DataFrame(port_rows).T
    port_test = pd.DataFrame({
        k: metrics_row(r, test_a, None, ew_bh) for k, r in
        [("Igual peso comprar y mantener", ew_bh), ("Cartera fuerza bruta", res_b), ("Cartera QAOA simulado", res_q)]
    }).T
    results["portfolio"] = {
        "universe": list(uni.columns),
        "params": vp_kw,
        "table_full": json.loads(port_table.to_json(orient="index")),
        "table_test": json.loads(port_test.to_json(orient="index")),
        "qaoa_found_optimum_rate": float(diag["found_optimum"].mean()),
        "qaoa_mean_p_optimal": float(diag["p_optimal"].mean()),
        "qaoa_same_selection_as_brute_rate": agree,
        "rebalances": len(diag),
        "fraction_in_cash": float(diag["in_cash"].mean()),
    }
    rep.heading("B. Selección de cartera con QAOA simulado (8 criptos, 3 elegidas, rebalanceo cada 30 días)")
    rep.paragraph(
        f"En {len(diag)} rebalanceos, QAOA simulado (p=2, 256 disparos) encontró el óptimo exacto en "
        f"{diag['found_optimum'].mean():.0%} de los casos. La probabilidad media de medir el óptimo en un disparo fue "
        f"{diag['p_optimal'].mean():.1%} (con selección uniforme al azar sería {1/256:.1%}). "
        f"La fuerza bruta clásica resuelve el mismo problema exactamente y en microsegundos. "
        f"Parámetros fijados de antemano, sin optimizar: {vp_kw}."
    )
    eq_p = {k: v.loc[port_start:] for k, v in {
        "Igual peso comprar y mantener": ew_bh.equity, f"{main_asset} comprar y mantener": btc_bh_u.equity,
        "Cartera fuerza bruta": res_b.equity, "Cartera QAOA simulado": res_q.equity}.items()}
    eq_p = {k: v / v.iloc[0] * CFG.initial_capital for k, v in eq_p.items()}
    pb = {"Igual peso comprar y mantener", f"{main_asset} comprar y mantener"}
    rep.image(save_fig(plot_equity(eq_p, pb, "Cartera: período completo"), out / "equity_portfolio.png"), "equity cartera")
    rep.image(save_fig(plot_drawdown(eq_p, pb, "Cartera: drawdown"), out / "drawdown_portfolio.png"), "dd cartera")
    rep.table(port_table, "Cartera: período completo")
    rep.table(port_test, "Cartera: período de prueba")

    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(results, indent=2, default=str, ensure_ascii=False))
    rep.heading("Interpretación")
    rep.paragraph("Ver docs/resultados_fase1.md para la lectura honesta de estos números.")
    path = rep.save(out / "report.html")

    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", 20)
    print("FUENTE:", source)
    print("\n== Train/Val/Test ==\n", split_table.round(3).to_string())
    print("\nDSR train:", results["dsr_train"], "n_trials:", results["n_trials"])
    print("\n== Walk-forward OOS desde", oos.date(), "==\n", wf_table.round(3).to_string())
    print("PSR walk-forward:", results["walk_forward_psr"])
    print("\nSegmentos espectral:\n", seg.to_string())
    print("\n== Robustez ==\n", json.dumps(results["robustness"], indent=1))
    print("\n== Fuera de activo ==\n", eth_table.round(3).to_string())
    print("\n== Cartera completa ==\n", port_table.round(3).to_string())
    print("\n== Cartera prueba ==\n", port_test.round(3).to_string())
    print(json.dumps({k: v for k, v in results["portfolio"].items() if "table" not in k}, indent=1, default=str))
    print(f"\nReporte: {path}  ({time.time() - t_start:.0f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
