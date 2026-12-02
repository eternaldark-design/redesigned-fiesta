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
  if (g.strategy === "indicators") {
    const bb = Q.bollinger(p, 20, 2), md = Q.macd(p);
    for (const [name, js] of [["sma20", Q.sma(p, 20)], ["ema20", Q.ema(p, 20)], ["rsi14", Q.rsi(p, 14)],
                              ["bb_upper", bb.upper], ["bb_lower", bb.lower], ["macd", md.macd], ["macd_signal", md.signal]]) {
      let maxErr = 0, nanMismatch = 0;
      g[name].forEach((ref, i) => {
        if (ref === null) { if (Number.isFinite(js[i])) nanMismatch++; return; }
        maxErr = Math.max(maxErr, Math.abs(js[i] - ref) / Math.max(1, Math.abs(ref)));
      });
      check(maxErr < 1e-9 && nanMismatch === 0, `${g.asset} ${name}: error ${maxErr}, NaN distintos ${nanMismatch}`);
      console.log(`${maxErr < 1e-9 && !nanMismatch ? "ok " : "MAL"} ${g.asset} ${name} vs pandas (error máx ${maxErr.toExponential(2)})`);
    }
    continue;
  }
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

// Velas semanales: conservan apertura, cierre, extremos y volumen total
const O = loadJs("ohlc.js", "QL_OHLC");
for (const a of Object.keys(O.assets)) {
  const d = O.assets[a];
  const w = Q.toWeekly(O.dates, d.o, d.h, d.l, d.c, d.v);
  check(Math.abs(w.v.reduce((x, y) => x + y, 0) - d.v.reduce((x, y) => x + y, 0)) < 1, `${a}: volumen semanal`);
  check(w.c[w.c.length - 1] === d.c[d.c.length - 1] && w.o[0] === d.o[0], `${a}: apertura/cierre semanales`);
  check(Math.max(...w.h) === Math.max(...d.h) && Math.min(...w.l) === Math.min(...d.l), `${a}: extremos semanales`);
  check(w.dates.every((x, i) => i === 0 || new Date(x) - new Date(w.dates[i - 1]) <= 7 * 864e5), `${a}: semanas consecutivas`);
  check(d.c.every((x, i) => x === prices.series[a][i]), `${a}: el cierre OHLC es el mismo que usa el motor`);
  const mo = Q.toPeriod(O.dates, d.o, d.h, d.l, d.c, d.v, "M");
  check(mo.dates.every((x, i) => i === 0 || x.slice(0, 7) !== mo.dates[i - 1].slice(0, 7)) && mo.c.at(-1) === d.c.at(-1), `${a}: velas mensuales`);
  const ha = Q.heikinAshi(d.o, d.h, d.l, d.c);
  check(ha.h.every((x, i) => x >= Math.max(ha.o[i], ha.c[i]) - 1e-9) && ha.l.every((x, i) => x <= Math.min(ha.o[i], ha.c[i]) + 1e-9), `${a}: Heikin Ashi consistente`);
  check(d.h.every((x, i) => x >= Math.max(d.o[i], d.c[i])) && d.l.every((x, i) => x <= Math.min(d.o[i], d.c[i])), `${a}: velas consistentes`);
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
