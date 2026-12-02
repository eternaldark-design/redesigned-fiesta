"""Fase 2: reevaluación con costos realistas, universo sin supervivientes, soles y pruebas estadísticas.

Regla: NO se vuelven a optimizar parámetros. Se usan los elegidos en la fase 1
(con entrenamiento 2018-01 → 2022-06) y las mismas grillas para walk-forward y PBO.

Uso:
    python scripts/run_phase2.py [--refresh] [--n-boot 2000]

Salida: reports/phase2/report.html, PNGs y results.json. Resultados ILUSTRATIVOS e HIPOTÉTICOS.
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

from quantlab.backtest import COST_PRESETS, BacktestConfig, buy_and_hold, run_backtest
from quantlab.backtest.stats import bootstrap_sharpe_diff, probability_of_backtest_overfitting
from quantlab.backtest.validation import run_grid, walk_forward
from quantlab.config import DEFAULT_CRYPTO_UNIVERSE, REPORTS_DIR
from quantlab.data import (
    TOP20_2018_01,
    apply_delisting,
    equity_in_pen,
    load_universe,
    load_usdpen,
    mask_prices,
    point_in_time_eligibility,
    to_panel,
)
from quantlab.data.universe import TOP20_2018_01_MISSING
from quantlab.reports import HtmlReport, plot_drawdown, plot_equity, save_fig
from quantlab.strategies import AlwaysLong, MovingAverageCross, SpectralInterference, VariationalPortfolio

START = "2018-01-01"
TEST_START = "2024-09-08"  # inicio del período de prueba de la fase 1
MA_PARAMS = {"fast": 10, "slow": 50}  # elegidos en la fase 1 (entrenamiento)
SPEC_PARAMS = {"periods": (20.0, 40.0, 80.0), "memory": 3.0, "entry_threshold": 0.0, "trend_filter": False}
MA_GRID = {"fast": [10, 20, 50], "slow": [50, 100, 200]}
SPEC_GRID = {
    "periods": [(7.0, 14.0, 28.0), (10.0, 20.0, 40.0), (20.0, 40.0, 80.0)],
    "memory": [1.5, 3.0],
    "entry_threshold": [0.0, 0.25],
    "trend_filter": [False, True],
}
VP_PARAMS = dict(lookback=90, rebalance_every=30, n_select=3, risk_aversion=1.0)
MAIN_COST = "global_exchange_taker"
FX_SPREAD_BPS = 50.0  # supuesto: 0.5 % por conversión USD<->PEN
COLS = ["cagr", "sharpe", "max_drawdown", "ann_vol", "n_trades", "exposure_time"]


def m(res, start=None, end=None, extra=None) -> dict:
    out = {k: res.metrics(start, end).get(k) for k in COLS}
    yrs = res.metrics(start, end).get("years") or np.nan
    out["cost_drag_annual"] = float(res.costs.loc[start:end].sum() / yrs)
    if extra:
        out.update(extra)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--n-boot", type=int, default=2000)
    ap.add_argument("--out", default=str(REPORTS_DIR / "phase2"))
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.WARNING)
    warnings.filterwarnings("ignore", category=RuntimeWarning)
    out = Path(args.out)
    t0 = time.time()
    R: dict = {"note": "Resultados ilustrativos e hipotéticos (backtest).", "cost_presets": {
        k: {"description": v.description, "commission_bps": v.commission_bps, "half_spread_bps": v.half_spread_bps,
            "vol_slippage_coef": v.vol_slippage_coef, "min_fee_usd": v.min_fee_usd} for k, v in COST_PRESETS.items()}}

    tickers = sorted(set(TOP20_2018_01) | set(DEFAULT_CRYPTO_UNIVERSE))
    data = load_universe(tickers, start=START, refresh=args.refresh)
    close = to_panel(data, "close")
    volume = to_panel(data, "volume")
    source = "HISTÓRICO REAL: Yahoo Finance (yfinance, diario, cierre 00:00 UTC); PEN=X para soles"
    btc = close[["BTC-USD"]].dropna()
    btc.attrs["source"] = source

    rep = HtmlReport("Fase 2: costos realistas, universo sin supervivientes, soles y pruebas estadísticas", source)
    rep.note("Parámetros fijados en la fase 1; aquí NO se re-optimiza nada. Los presets de costos son supuestos "
             "ilustrativos que debes verificar con tu exchange. El período de prueba de la fase 1 ya fue observado.")

    # ---------------------------------------------------------- 1. Costos
    rows = {}
    for preset in COST_PRESETS:
        cfg = BacktestConfig(cost_model=preset)
        runs = {
            "Comprar y mantener": buy_and_hold(btc, cfg),
            "Siempre largo + vol-target": run_backtest(btc, AlwaysLong().generate_signals(btc), cfg),
            "Cruce de medias 10/50": run_backtest(btc, MovingAverageCross(**MA_PARAMS).generate_signals(btc), cfg),
            "Interferencia espectral": run_backtest(btc, SpectralInterference(**SPEC_PARAMS).generate_signals(btc), cfg),
        }
        for name, res in runs.items():
            rows[(preset, name, "2018→hoy")] = m(res)
            rows[(preset, name, "prueba (2024-09→)")] = m(res, TEST_START)
    cost_tbl = pd.DataFrame(rows).T
    cost_tbl.index.names = ["costos", "estrategia", "período"]
    R["cost_sensitivity"] = json.loads(cost_tbl.reset_index().to_json(orient="records"))
    rep.heading("1. Sensibilidad a costos (BTC-USD, parámetros fijos de la fase 1)")
    rep.table(cost_tbl[["cagr", "sharpe", "max_drawdown", "cost_drag_annual", "n_trades"]],
              "cost_drag_annual = costos pagados por año como fracción del capital")

    # ---------------------------------------------------------- 2. Walk-forward + bootstrap + PBO
    cfg = BacktestConfig(cost_model=MAIN_COST)
    bh = buy_and_hold(btc, cfg, name="Comprar y mantener")
    wf = {
        "Cruce de medias (WF)": walk_forward(MovingAverageCross(), MA_GRID, btc, cfg, 730, 180),
        "Interferencia espectral (WF)": walk_forward(SpectralInterference(), SPEC_GRID, btc, cfg, 730, 180),
    }
    oos = next(iter(wf.values())).oos_start
    al = run_backtest(btc, AlwaysLong().generate_signals(btc), cfg)
    stat_rows = {}
    for name, res in [("Siempre largo + vol-target", al)] + [(k, v.result) for k, v in wf.items()]:
        b = bootstrap_sharpe_diff(res.returns.loc[oos:], bh.returns.loc[oos:], n_boot=args.n_boot, block=20)
        stat_rows[name] = {**m(res, oos), **{k: b[k] for k in (
            "sharpe_diff", "diff_ci_low", "diff_ci_high", "p_diff_le_0", "strategy_sharpe_ci_low", "strategy_sharpe_ci_high")}}
    stat_rows["Comprar y mantener"] = m(bh, oos)
    bb = bootstrap_sharpe_diff(bh.returns.loc[oos:], bh.returns.loc[oos:] * 0, n_boot=args.n_boot)
    stat_rows["Comprar y mantener"].update(
        {"strategy_sharpe_ci_low": bb["strategy_sharpe_ci_low"], "strategy_sharpe_ci_high": bb["strategy_sharpe_ci_high"]})
    stat_tbl = pd.DataFrame(stat_rows).T
    R["walk_forward_bootstrap"] = {"oos_start": str(oos.date()), "cost_model": MAIN_COST,
                                   "table": json.loads(stat_tbl.to_json(orient="index"))}

    pbo = {}
    for label, strat, grid in [("Cruce de medias", MovingAverageCross(), MA_GRID),
                               ("Interferencia espectral", SpectralInterference(), SPEC_GRID)]:
        g = run_grid(strat, grid, btc, cfg)
        mat = pd.DataFrame({str(p): r.returns for p, r in g.values()}).loc["2018-08-01":]  # tras calentamiento
        pbo[label] = probability_of_backtest_overfitting(mat, n_blocks=12)
    R["pbo"] = pbo

    rep.heading(f"2. Walk-forward con costos '{MAIN_COST}' y bootstrap por bloques (desde {oos.date()})")
    rep.paragraph("Intervalos del 95 % por bootstrap estacionario (bloques de 20 días en promedio, "
                  f"{args.n_boot} réplicas). sharpe_diff = Sharpe estrategia − Sharpe comprar y mantener. "
                  "p_diff_le_0 = proporción de réplicas en que la estrategia NO supera al benchmark.")
    rep.table(stat_tbl)
    eq_wf = {"Comprar y mantener": bh.equity, "Siempre largo + vol-target": al.equity,
             **{k: v.result.equity for k, v in wf.items()}}
    eq_wf = {k: v.loc[oos:] / v.loc[oos:].iloc[0] * 10_000 for k, v in eq_wf.items()}
    rep.image(save_fig(plot_equity(eq_wf, {"Comprar y mantener", "Siempre largo + vol-target"},
                                   f"Walk-forward fuera de muestra, costos {MAIN_COST}"), out / "equity_wf.png"), "wf")
    rep.heading("Probability of Backtest Overfitting (CSCV, 12 bloques, 924 particiones)")
    rep.table(pd.DataFrame(pbo).T, "PBO ≥ 0.5: elegir la 'mejor' configuración no ayuda fuera de muestra")

    # ---------------------------------------------------------- 3. Soles
    try:
        fx = load_usdpen(START, refresh=args.refresh)
        fx0 = fx.iloc[0]
        pen_rows, eq_pen = {}, {}
        for name, res in [("Comprar y mantener BTC", bh), ("Cruce de medias 10/50",
                          run_backtest(btc, MovingAverageCross(**MA_PARAMS).generate_signals(btc), cfg))]:
            pen = equity_in_pen(res.equity, fx, initial_pen=10_000 * fx0, fx_spread_bps=FX_SPREAD_BPS)
            yrs = (pen.index[-1] - pen.index[0]).days / 365
            usd_cagr = (res.equity.iloc[-1] / res.equity.loc[pen.index[0]:].iloc[0]) ** (1 / yrs) - 1
            pen_rows[name] = {"cagr_usd": usd_cagr, "cagr_pen": (pen.iloc[-1] / pen.iloc[0]) ** (1 / yrs) - 1,
                              "final_pen": pen.iloc[-1], "initial_pen": 10_000 * fx0}
            eq_pen[name] = pen
        fx_aligned = fx.loc[btc.index[0]:]
        R["pen"] = {"usdpen_start": float(fx0), "usdpen_end": float(fx.iloc[-1]),
                    "fx_spread_bps": FX_SPREAD_BPS, "table": pen_rows,
                    "pen_change_pct": float(fx_aligned.iloc[-1] / fx_aligned.iloc[0] - 1)}
        rep.heading("3. Resultados en soles (inversor que fondea en PEN)")
        rep.paragraph(f"USD/PEN pasó de {fx0:.3f} a {fx.iloc[-1]:.3f}. Spread cambiario supuesto: "
                      f"{FX_SPREAD_BPS:.0f} bps por conversión (entrada y salida).")
        rep.table(pd.DataFrame(pen_rows).T)
    except Exception as exc:  # noqa: BLE001
        R["pen"] = {"error": str(exc)}

    # ---------------------------------------------------------- 4. Sesgo de supervivencia
    pit = apply_delisting(close[[t for t in TOP20_2018_01 if t in close]].loc[START:])
    surv = close[DEFAULT_CRYPTO_UNIVERSE].loc[START:]
    pit.attrs["source"] = surv.attrs["source"] = source
    ew_pit = buy_and_hold(pit, cfg, name="Igual peso top-20 de 2018 (point-in-time)")
    ew_surv = buy_and_hold(surv, cfg, name="Igual peso supervivientes de hoy (fase 1)")
    btc_bh = buy_and_hold(close[["BTC-USD"]].loc[START:], cfg, name="BTC comprar y mantener")
    final_val = {c: float(pit[c].dropna().iloc[-1] / pit[c].dropna().iloc[0] - 1) for c in pit.columns}

    elig = point_in_time_eligibility(pit, volume[pit.columns].loc[START:], min_history=90, top_n=10, volume_window=30)
    sig_pit = {}
    vp = {}
    for solver in ("brute", "qaoa"):
        strat = VariationalPortfolio(**VP_PARAMS, solver=solver, qaoa_p=2, seed=0)
        sig_pit[solver] = strat.generate_signals(mask_prices(pit, elig))
        vp[solver] = strat
    res_b = run_backtest(pit, sig_pit["brute"], cfg, name="Cartera fuerza bruta (PIT)")
    res_q = run_backtest(pit, sig_pit["qaoa"], cfg, name="Cartera QAOA simulado (PIT)")
    res_surv = run_backtest(surv, VariationalPortfolio(**VP_PARAMS, solver="brute").generate_signals(surv), cfg,
                            name="Cartera fuerza bruta (supervivientes)")
    ps = pit.index[90]
    # Control: selección aleatoria con el mismo número de activos, mismo filtro y misma regla de efectivo
    rand_rows = []
    masked = mask_prices(pit, elig)
    for seed in range(30):
        rs = run_backtest(pit, VariationalPortfolio(**VP_PARAMS, solver="random", seed=seed).generate_signals(masked), cfg)
        mm = rs.metrics(ps)
        rand_rows.append({"seed": seed, "cagr": mm["cagr"], "sharpe": mm["sharpe"]})
    rand = pd.DataFrame(rand_rows)
    # ¿Depende el resultado de QAOA de la semilla del optimizador? (misma estrategia, distinta semilla)
    qaoa_seeds = []
    for seed in range(5):
        rq = res_q if seed == 0 else run_backtest(
            pit, VariationalPortfolio(**VP_PARAMS, solver="qaoa", qaoa_p=2, seed=seed).generate_signals(masked), cfg)
        mq = rq.metrics(ps)
        rt = run_backtest(pit, VariationalPortfolio(**VP_PARAMS, solver="topk", seed=seed).generate_signals(masked), cfg)
        mt = rt.metrics(ps)
        qaoa_seeds.append({"seed": seed, "qaoa_cagr": mq["cagr"], "qaoa_sharpe": mq["sharpe"],
                           "topk_classical_cagr": mt["cagr"], "topk_classical_sharpe": mt["sharpe"]})
    surv_rows = {
        ew_surv.name: m(ew_surv, ps), ew_pit.name: m(ew_pit, ps), btc_bh.name: m(btc_bh, ps),
        res_surv.name: m(res_surv, ps), res_b.name: m(res_b, ps), res_q.name: m(res_q, ps),
    }
    surv_tbl = pd.DataFrame(surv_rows).T
    diag = pd.DataFrame(vp["qaoa"].diagnostics)
    agree = float(np.mean([tuple(sorted(a["selected"])) == tuple(sorted(b["selected"]))
                           for a, b in zip(vp["qaoa"].diagnostics, vp["brute"].diagnostics)]))
    R["survivorship"] = {
        "pit_universe": list(pit.columns), "missing_from_yahoo": TOP20_2018_01_MISSING,
        "survivor_universe": DEFAULT_CRYPTO_UNIVERSE, "start": str(ps.date()),
        "table": json.loads(surv_tbl.to_json(orient="index")),
        "pit_coin_total_return_since_2018": final_val,
        "qaoa_found_optimum_rate": float(diag["found_optimum"].mean()),
        "qaoa_same_selection_as_brute_rate": agree,
        "qaoa_mean_p_optimal": float(diag["p_optimal"].mean()),
        "n_rebalances": int(len(diag)), "fraction_in_cash": float(diag["in_cash"].mean()),
        "liquidity_filter": "top 10 por volumen en USD (mediana 30 días), 90 días de historia mínima",
    }
    rand_summary = {
        "n_seeds": len(rand),
        "cagr_median": float(rand["cagr"].median()),
        "cagr_p10": float(rand["cagr"].quantile(0.1)),
        "cagr_p90": float(rand["cagr"].quantile(0.9)),
        "sharpe_median": float(rand["sharpe"].median()),
        "brute_sharpe_percentile": float((rand["sharpe"] < res_b.metrics(ps)["sharpe"]).mean()),
        "qaoa_sharpe_percentile": float((rand["sharpe"] < res_q.metrics(ps)["sharpe"]).mean()),
    }
    boot_pit = {name: bootstrap_sharpe_diff(r.returns.loc[ps:], ew_pit.returns.loc[ps:], n_boot=args.n_boot)
                for name, r in [("fuerza bruta", res_b), ("QAOA", res_q)]}
    R["survivorship"]["random_control"] = rand_summary
    R["survivorship"]["qaoa_by_seed"] = qaoa_seeds
    R["survivorship"]["bootstrap_vs_ew_pit"] = boot_pit
    rep.heading("4. Sesgo de supervivencia: universo elegido hoy vs. top 20 de enero de 2018")
    rep.paragraph(f"Universo point-in-time: {len(pit.columns)} monedas del top 20 de enero de 2018 "
                  f"(faltan en Yahoo: {', '.join(TOP20_2018_01_MISSING)}). Cartera: filtro de liquidez causal "
                  "(top 10 por volumen) y los mismos parámetros de la fase 1.")
    rep.table(surv_tbl[["cagr", "sharpe", "max_drawdown", "cost_drag_annual", "exposure_time"]],
              f"Desde {ps.date()}")
    rep.table(pd.DataFrame({"retorno total desde 2018-01-01": final_val}).sort_values("retorno total desde 2018-01-01"),
              "Cada moneda del top 20 de 2018: retorno total hasta hoy")
    eq_s = {k: v.loc[ps:] / v.loc[ps:].iloc[0] * 10_000 for k, v in {
        ew_surv.name: ew_surv.equity, ew_pit.name: ew_pit.equity, btc_bh.name: btc_bh.equity,
        res_b.name: res_b.equity, res_q.name: res_q.equity}.items()}
    bench = {ew_surv.name, ew_pit.name, btc_bh.name}
    rep.image(save_fig(plot_equity(eq_s, bench, "Universo de supervivientes vs. point-in-time"), out / "equity_survivorship.png"), "surv")
    rep.image(save_fig(plot_drawdown(eq_s, bench, "Drawdown"), out / "drawdown_survivorship.png"), "surv dd")
    rep.table(pd.DataFrame({"selección aleatoria (30 semillas)": rand_summary}),
              "Control: misma regla con selección AL AZAR. Percentil = fracción de semillas aleatorias superadas")
    rep.table(pd.DataFrame(qaoa_seeds).set_index("seed"), "QAOA simulado vs. control clásico 'al azar entre las 5 mejores carteras', por semilla")
    rep.table(pd.DataFrame(boot_pit).T[["sharpe_diff", "diff_ci_low", "diff_ci_high", "p_diff_le_0"]],
              "Bootstrap: cartera vs. igual peso point-in-time")
    rep.paragraph(f"QAOA simulado (10 qubits como máximo) coincidió con la fuerza bruta en {agree:.0%} de "
                  f"{len(diag)} rebalanceos.")

    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(R, indent=2, default=str, ensure_ascii=False))
    rep.heading("Interpretación")
    rep.paragraph("Ver docs/resultados_fase2.md.")
    path = rep.save(out / "report.html")

    pd.set_option("display.width", 220)
    pd.set_option("display.max_columns", 20)
    print("== Costos ==\n", cost_tbl[["cagr", "sharpe", "max_drawdown", "cost_drag_annual", "n_trades"]].round(3).to_string())
    print(f"\n== Walk-forward + bootstrap (desde {oos.date()}) ==\n", stat_tbl.round(3).to_string())
    print("\n== PBO ==\n", json.dumps(pbo, indent=1))
    print("\n== PEN ==\n", json.dumps(R["pen"], indent=1, default=str))
    print("\n== Supervivencia ==\n", surv_tbl.round(3).to_string())
    print(json.dumps({k: v for k, v in R["survivorship"].items() if k not in ("table", "pit_coin_total_return_since_2018", "pit_universe", "survivor_universe")}, indent=1, default=str))
    print(f"\nReporte: {path} ({time.time() - t0:.0f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
