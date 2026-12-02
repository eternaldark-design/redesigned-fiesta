// Comprueba que todas las clases se generan y que las prácticas son válidas para muchas semillas.
"use strict";
const fs = require("fs");
const path = require("path");
const Q = require("../app/src/main/assets/www/js/core.js");
const makeMarket = require("../app/src/main/assets/www/js/market.js");
const makeLessons = require("../app/src/main/assets/www/js/lessons.js");
const load = (f, n) => { const t = fs.readFileSync(path.join(__dirname, "../app/src/main/assets/www/data", f), "utf8").trim(); return JSON.parse(t.slice(`window.${n}=`.length, -1)); };
const M = makeMarket(load("ohlc.js", "QL_OHLC"), Q);
const R = load("results.js", "QL_RESULTS");
const LS = makeLessons(M, Q, R);
let fails = 0, checks = 0;
const check = (c, m) => { checks++; if (!c) { fails++; console.error("FALLA:", m); } };
const S = M.series("BTC-USD");
const bad = (s) => /NaN|undefined|Infinity|null/.test(String(s));
function checkChart(c, where) {
  if (!c) return;
  check(S.pos.has(c.from) || c.from >= S.dates[0], `${where}: from ${c.from}`);
  check(c.from <= c.to, `${where}: rango ${c.from} > ${c.to}`);
  for (const m of c.markers || []) check(S.pos.has(m.date) && m.date >= c.from && m.date <= (c.reveal || c.to), `${where}: marcador ${m.date} fuera de rango`);
  if (c.reveal) check(c.reveal > c.to, `${where}: reveal`);
  for (const p of c.priceLines || []) check(Number.isFinite(p.price), `${where}: línea de precio`);
}
for (const L of LS.list) {
  const blocks = L.blocks();
  check(blocks.length > 0, `${L.id}: sin bloques`);
  for (const b of blocks) {
    if (b.type === "chart") checkChart(b, `${L.id} bloque`);
    check(!bad(b.html || "") && !bad(b.caption || "") && !bad(JSON.stringify(b.rows || [])), `${L.id}: texto con valores inválidos: ${String(b.html || b.caption || JSON.stringify(b.rows || b.type)).slice(0, 120)}`);
  }
  let nq = 0;
  for (let seed = 1; seed <= 60; seed++) {
    const qs = L.practice(LS.rng(seed));
    check(qs.length >= 2, `${L.id} semilla ${seed}: solo ${qs.length} preguntas`);
    for (const q of qs) {
      nq++;
      check(q.options.length >= 2 && new Set(q.options).size === q.options.length, `${L.id} s${seed}: opciones repetidas ${JSON.stringify(q.options)}`);
      check(q.answer >= 0 && q.answer < q.options.length, `${L.id} s${seed}: respuesta fuera de rango`);
      check(!bad(q.prompt) && !bad(q.explain) && !q.options.some(bad), `${L.id} s${seed}: valores inválidos en "${q.prompt.slice(0, 80)}"`);
      checkChart(q.chart, `${L.id} s${seed}`);
    }
  }
  console.log(`ok  ${L.id}: ${blocks.length} bloques, ${nq} preguntas generadas`);
}
// Verificaciones de corrección independientes en preguntas con respuesta calculable
for (let seed = 1; seed <= 60; seed++) {
  const q = LS.list[0].practice(LS.rng(seed))[0]; // alcista/bajista
  const d = q.chart.markers[0].date, i = S.pos.get(d);
  check(q.options[q.answer].startsWith(S.c[i] > S.o[i] ? "Alcista" : "Bajista"), `velas s${seed}: color incorrecto`);
}
console.log(`\n${checks - fails}/${checks} comprobaciones correctas`);
process.exit(fails ? 1 : 0);
