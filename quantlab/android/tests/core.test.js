// Verifica que el motor JS de la app reproduce al motor Python (casos "golden").
// Ejecutar: node android/tests/core.test.js   (después de scripts/export_app_data.py)
"use strict";
const fs = require("fs");
const path = require("path");
const Q = require("../app/src/main/assets/www/js/core.js");

const golden = JSON.parse(fs.readFileSync(path.join(__dirname, "golden.json"), "utf8"));
function loadJs(file, name) {
  const txt = fs.readFileSync(path.join(__dirname, "../app/src/main/assets/www/data", file), "utf8").trim();
  return JSON.parse(txt.slice(`window.${name}=`.length, -1));
}
const prices = loadJs("prices.js", "QL_PRICES");
const testStart = prices.dates.indexOf("2024-09-08");
let failures = 0, checks = 0;

function relErr(a, b) { return Math.abs(a - b) / Math.max(1e-12, Math.abs(b)); }
function check(cond, msg) { checks++; if (!cond) { failures++; console.error("FALLA:", msg); } }

for (const g of golden) {
  const p = prices.series[g.asset];
  const cfg = { cost_model: g.cost_model };
  const label = `${g.asset} ${g.strategy} ${JSON.stringify(g.params)} ${g.cost_model}`;
  let res;
  if (g.strategy === "buy_and_hold") {
    res = Q.buyAndHold(p, cfg, g.asset);
  } else {
    const sig = Q.STRATEGIES[g.strategy](p, g.params);
    const diffSig = sig.reduce((acc, s, i) => acc + (s !== g.signals[i] ? 1 : 0), 0);
    check(diffSig === 0, `${label}: ${diffSig} señales distintas`);
    res = Q.runBacktest(p, sig, cfg, g.asset);
    const m = Q.metrics(res, testStart);
    for (const k of ["cagr", "sharpe", "max_drawdown", "ann_vol", "total_return", "exposure_time"]) {
      check(relErr(m[k], g.metrics_test[k]) < 1e-6 || Math.abs(m[k] - g.metrics_test[k]) < 1e-9,
        `${label}: métrica ${k} JS=${m[k]} PY=${g.metrics_test[k]}`);
    }
    check(m.n_trades === g.metrics_test.n_trades, `${label}: n_trades prueba JS=${m.n_trades} PY=${g.metrics_test.n_trades}`);
  }
  let maxErr = 0;
  for (let i = 0; i < p.length; i++) maxErr = Math.max(maxErr, relErr(res.equity[i], g.equity[i]));
  check(maxErr < 1e-8, `${label}: error relativo máximo de equity ${maxErr}`);
  check(res.trades.length === g.n_trades, `${label}: operaciones JS=${res.trades.length} PY=${g.n_trades}`);
  console.log(`${maxErr < 1e-8 ? "ok " : "MAL"} ${label}  (error máx ${maxErr.toExponential(2)})`);
}

// QAOA: el estado debe estar normalizado y con γ=β=0 ser uniforme
const costs = Q.quboCosts([0.5, 0.2, -0.1, 0.4], [[0.2, 0.05, 0, 0], [0.05, 0.3, 0, 0], [0, 0, 0.1, 0], [0, 0, 0, 0.25]], 2);
const pr = Q.qaoaState([0.7], [0.4], costs.map((c) => c / Math.max(...costs)), 4);
check(Math.abs(pr.reduce((a, b) => a + b, 0) - 1) < 1e-12, "QAOA: estado no normalizado");
const u = Q.qaoaState([0], [0], costs, 4);
check(u.every((v) => Math.abs(v - 1 / 16) < 1e-12), "QAOA: con γ=β=0 debe ser uniforme");
const best = Q.qaoaP1(costs, 4);
const opt = costs.indexOf(Math.min(...costs));
check(best.prob[opt] > 1 / 16, "QAOA p=1 debe amplificar el óptimo sobre 1/2^n");

console.log(`\n${checks - failures}/${checks} comprobaciones correctas`);
process.exit(failures ? 1 : 0);
