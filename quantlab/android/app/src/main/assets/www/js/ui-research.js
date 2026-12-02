/* Pestaña Investigación: resultados de las fases 1 y 2, laboratorio QAOA y qué es cuántico de verdad. */
(function () {
  "use strict";
  const { Q, P, R, $, pct, num, usd, cls, colors, table, renderers } = window.QL;

  // ------------------------------------------------------------ QAOA
  const LAB = P.lab_assets;
  const labLog = LAB.map((a) => P.series[a].map((v, t, arr) => (t ? Math.log(v / arr[t - 1]) : NaN)));
  const LOOK = 90, HORIZON = 30;
  const reb = [];
  for (let t = LOOK; t < P.dates.length - HORIZON; t += 30) reb.push(t);
  const slider = $("#q-date");
  slider.max = reb.length - 1;
  slider.value = reb.findIndex((t) => P.dates[t] >= "2021-11-01");
  const dateLabel = () => ($("#q-date-label").textContent = P.dates[reb[+slider.value]]);
  slider.addEventListener("input", dateLabel);
  dateLabel();

  function mulberry32(a) { return function () { a |= 0; a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
  function comb(n, k) { let r = 1; for (let i = 1; i <= k; i++) r = (r * (n - k + i)) / i; return r; }

  function runQaoa() {
    const t = reb[+slider.value], k = +$("#q-k").value, q = +$("#q-q").value, n = LAB.length;
    const win = labLog.map((s) => s.slice(t - LOOK + 1, t + 1));
    const mu = win.map((s) => Q.mean(s) * 365);
    const cov = win.map((a) => win.map((b) => { const ma = Q.mean(a), mb = Q.mean(b); let c = 0; for (let i = 0; i < a.length; i++) c += (a[i] - ma) * (b[i] - mb); return (c / (a.length - 1)) * 365; }));
    const costs = Q.quboCosts(mu, cov, k, q);
    const Z = Q.bitstrings(n);
    const opt = costs.indexOf(Math.min(...costs));
    const t0 = performance.now();
    const qa = Q.qaoaP1(costs, n, 32);
    const ms = performance.now() - t0;
    // "Medición": 256 disparos, se elige el de menor costo (como en hardware real)
    const rnd = mulberry32(t * 7 + k * 13 + Math.round(q * 10));
    const cdf = []; let acc = 0; for (const v of qa.prob) cdf.push((acc += v));
    let chosen = -1;
    const seen = new Set();
    for (let s = 0; s < 256; s++) { const u = rnd() * acc; let lo = 0, hi = cdf.length - 1; while (lo < hi) { const mid = (lo + hi) >> 1; if (cdf[mid] < u) lo = mid + 1; else hi = mid; } seen.add(lo); if (chosen < 0 || costs[lo] < costs[chosen]) chosen = lo; }
    let feasMass = 0;
    for (let b = 0; b < qa.prob.length; b++) if (Z[b].reduce((x, y) => x + y, 0) === k) feasMass += qa.prob[b];
    const names = (b) => LAB.filter((_, i) => Z[b][i]).map((a) => a.replace("-USD", "")).join(" + ") || "(vacía)";
    const fwd = (b) => { const sel = LAB.map((_, i) => i).filter((i) => Z[b][i]); return Q.mean(sel.map((i) => P.series[LAB[i]][t + HORIZON] / P.series[LAB[i]][t] - 1)); };
    const allEw = Q.mean(LAB.map((a) => P.series[a][t + HORIZON] / P.series[a][t] - 1));
    const estRet = (b) => Q.mean(LAB.map((_, i) => i).filter((i) => Z[b][i]).map((i) => mu[i]));
    const top = Array.from(qa.prob.keys()).sort((a, b) => qa.prob[b] - qa.prob[a]).slice(0, 8);
    const maxP = qa.prob[top[0]];
    const distinct = seen.size;
    const feasible = comb(n, k);

    const col = colors();
    let html = `<div class="card"><h3 style="margin-top:0">Lo que dicen los datos al ${P.dates[t]}</h3>
      ${table(["Moneda", "μ estimado (anual)", "Volatilidad"], LAB.map((a, i) => [a.replace("-USD", ""), `<span class="${cls(mu[i])}">${pct(mu[i], 0)}</span>`, pct(Math.sqrt(cov[i][i]), 0)]),
        "μ con 90 días de datos: casi puro ruido (un error estándar típico es de ±100 % anual o más)")}</div>
      <div class="card"><h3 style="margin-top:0">Fuerza bruta vs. QAOA simulado</h3>
      <div class="kpis">
        <div class="kpi"><div class="k">Óptimo exacto (256 carteras revisadas)</div><div class="v" style="font-size:1rem">${names(opt)}</div></div>
        <div class="kpi"><div class="k">Elegida por QAOA (256 disparos)</div><div class="v" style="font-size:1rem">${names(chosen)}</div><div class="d">${chosen === opt ? "Coincide con el óptimo" : "No es el óptimo"}</div></div>
        <div class="kpi"><div class="k">P(medir el óptimo en 1 disparo)</div><div class="v">${pct(qa.prob[opt], 2)}</div><div class="d">Al azar: ${pct(1 / 256, 2)} (o ${pct(1 / feasible, 1)} entre carteras de ${k})</div></div>
        <div class="kpi"><div class="k">Probabilidad en carteras de ${k} activos</div><div class="v">${pct(feasMass, 0)}</div><div class="d">${feasible} carteras posibles</div></div>
        <div class="kpi"><div class="k">Disparos distintos medidos</div><div class="v">${distinct}</div><div class="d">de 256 disparos</div></div>
        <div class="kpi"><div class="k">Tiempo en tu teléfono</div><div class="v">${Math.round(ms)} ms</div><div class="d">1 capa, ${32 * 32} pares (γ, β) probados</div></div>
      </div>
      <h3>Las 8 carteras más probables al medir</h3>
      <div class="bars">${top.map((b) => `<div class="bar-row"><span class="bar-label">${b === opt ? "★ " : ""}${names(b)}</span><span class="bar-val">${pct(qa.prob[b], 2)}</span>
        <div class="bar-track"><div class="bar-fill ${b === opt ? "opt" : ""}" style="width:${(qa.prob[b] / maxP) * 100}%"></div></div></div>`).join("")}</div>
      <p class="small">★ = óptimo exacto. <b>Lectura honesta:</b> con 1 capa, el circuito pone ${pct(feasMass, 0)} de la probabilidad en carteras de ${k} activos
        (cumple la restricción), pero dentro de ellas el óptimo apenas destaca: ${pct(qa.prob[opt], 2)} vs. ${pct(feasMass / feasible, 2)} de promedio.
        Si QAOA "acierta", es sobre todo porque 256 disparos recorren ${distinct} carteras distintas: es casi una fuerza bruta por muestreo.</p>
      <p class="small muted">Es un algoritmo cuántico real, pero <b>simulado en una CPU clásica</b>: solo puede igualar a la fuerza bruta, nunca superarla.
        Para 8 activos ambos son instantáneos. Más capas (p) mejoran la concentración a cambio de más parámetros que optimizar.</p></div>
      <div class="card"><h3 style="margin-top:0">¿Qué pasó los 30 días siguientes? <span class="tag hypo">Hipotético</span></h3>
      ${table(["Cartera (igual peso)", "μ estimado", "Retorno real 30 días"], [
        [names(opt) + " (óptimo)", pct(estRet(opt), 0), `<span class="${cls(fwd(opt))}">${pct(fwd(opt))}</span>`],
        [names(chosen) + " (QAOA)", pct(estRet(chosen), 0), `<span class="${cls(fwd(chosen))}">${pct(fwd(chosen))}</span>`],
        ["Las 8 monedas", "—", `<span class="${cls(allEw)}">${pct(allEw)}</span>`]])}
      <p class="small muted">Mueve la fecha y compara: el "óptimo" según μ estimado no anticipa de forma fiable lo que viene.
        El cuello de botella es estimar μ, no optimizar. Universo con sesgo de supervivencia: son monedas que aún cotizan.</p></div>`;
    $("#q-out").innerHTML = html;
  }
  $("#q-run").addEventListener("click", () => { $("#q-out").innerHTML = '<p class="spinner">Simulando el circuito…</p>'; setTimeout(runQaoa, 20); });

  // ------------------------------------------------------------ RESULTADOS
  function renderResults() {
    const col = colors();
    const p1 = R.phase1, p2 = R.phase2;
    const out = $("#res-results");
    const test = p1.split_table.filter((r) => r["período"] === "test");
    const shortName = (s) => s.replace(/\{.*\}/, "").trim();
    const wfT = p2.walk_forward_bootstrap.table;
    const sv = p2.survivorship;
    let html = `<div class="warn">Backtests con datos históricos reales: ilustrativos e hipotéticos. Costos supuestos. El período de prueba ya fue observado varias veces.</div>
      <div class="card"><h3 style="margin-top:0">1. Walk-forward (la prueba más realista)</h3>
      <p class="small muted">Cada 6 meses se eligen los parámetros con los 2 años anteriores y se opera el semestre siguiente. Costos: exchange internacional.</p>
      <div id="r-wf"></div>
      ${table(["Estrategia", "CAGR", "Sharpe", "Δ Sharpe vs. comprar y mantener [IC 95 %]", "P(no lo supera)"],
        Object.entries(wfT).map(([k, v]) => [k, pct(v.cagr), num(v.sharpe), v.sharpe_diff != null ? `${num(v.sharpe_diff)} [${num(v.diff_ci_low)}; ${num(v.diff_ci_high)}]` : "—", v.p_diff_le_0 != null ? pct(v.p_diff_le_0, 0) : "—"]),
        `Desde ${p2.walk_forward_bootstrap.oos_start}. IC por bootstrap estacionario por bloques.`)}
      <p class="small"><b>Probabilidad de sobreajuste (PBO):</b> cruce de medias ${num(p2.pbo["Cruce de medias"].pbo)}, interferencia espectral ${num(p2.pbo["Interferencia espectral"].pbo)}.
        Un PBO ≥ 0,5 significa que elegir "la mejor" configuración no ayuda fuera de muestra.</p></div>

      <div class="card"><h3 style="margin-top:0">2. Período de prueba de la fase 1 (BTC, 2024-09 →)</h3>
      ${table(["Estrategia", "CAGR", "Sharpe", "Máx. caída"], test.map((r) => [shortName(r.estrategia), pct(r.cagr), num(r.sharpe), pct(r.max_drawdown, 0)]))}
      <p class="small muted">Parámetros elegidos solo con entrenamiento (2018-01 → 2022-06).</p></div>

      <div class="card"><h3 style="margin-top:0">3. Sesgo de supervivencia y cartera QAOA</h3>
      <p class="small muted">"Supervivientes" = monedas grandes hoy (elegidas con información del futuro). "Top 20 de 2018" = las que un inversor veía en enero de 2018, incluidas las que se hundieron.</p>
      <div id="r-sv"></div>
      ${table(["", "CAGR", "Sharpe", "Máx. caída"], Object.entries(sv.table).map(([k, v]) => [k, pct(v.cagr), num(v.sharpe), pct(v.max_drawdown, 0)]), `Desde ${sv.start}`)}
      <p class="small">Control con selección <b>al azar</b> (30 semillas): CAGR mediano ${pct(sv.random_control.cagr_median)} [p10 ${pct(sv.random_control.cagr_p10)}; p90 ${pct(sv.random_control.cagr_p90)}].
        QAOA por semilla: ${sv.qaoa_by_seed.map((x) => pct(x.qaoa_cagr)).join(", ")}; control clásico "al azar entre las 5 mejores": ${sv.qaoa_by_seed.map((x) => pct(x.topk_classical_cagr)).join(", ")}.</p>
      <p class="small muted">QAOA salió algo mejor que la fuerza bruta, pero su ventaja frente al benchmark no es significativa (P = ${pct(sv.bootstrap_vs_ew_pit.QAOA.p_diff_le_0, 0)} de no superarlo) y no supera a mantener solo BTC.
        No se pudo explicar la diferencia con la fuerza bruta: hay que repetir la prueba en otro universo antes de creer en ella.</p></div>

      <div class="card"><h3 style="margin-top:0">4. Costos según dónde operes (cruce de medias 10/50, BTC)</h3>
      ${table(["Costos (supuestos)", "CAGR 2018→", "CAGR prueba", "Costo/año"],
        Object.keys(p2.cost_presets).map((cp) => {
          const a = p2.cost_sensitivity.find((r) => r.costos === cp && r.estrategia === "Cruce de medias 10/50" && r["período"].startsWith("2018"));
          const b = p2.cost_sensitivity.find((r) => r.costos === cp && r.estrategia === "Cruce de medias 10/50" && r["período"].startsWith("prueba"));
          return [Q.COST_PRESETS[cp]?.label || cp, pct(a.cagr), pct(b.cagr), pct(a.cost_drag_annual)];
        }))}
      <p class="small muted">"2018→" incluye el período de entrenamiento, por eso se ve mejor.</p></div>

      <div class="card"><h3 style="margin-top:0">5. En soles</h3>
      ${table(["", "CAGR en USD", "CAGR en PEN"], Object.entries(p2.pen.table).map(([k, v]) => [k, pct(v.cagr_usd), pct(v.cagr_pen)]))}
      <p class="small muted">USD/PEN pasó de ${num(p2.pen.usdpen_start, 3)} a ${num(p2.pen.usdpen_end, 3)}: la depreciación del sol ayudó, pero puede ir en contra.
        Spread cambiario supuesto: ${p2.pen.fx_spread_bps} bps. Sin impuestos.</p></div>`;
    out.innerHTML = html;

    const wf = R.series_walk_forward, svs = R.series_survivorship;
    const palette = [col.b1, col.b2, col.s1, col.s2];
    if (wf) window.QCharts.lineChart($("#r-wf"), { title: "Capital base USD 10.000 (escala log)", dates: wf.dates, log: true,
      yFmt: (v) => Math.round(v / 1000) + " k", tipFmt: usd,
      series: Object.keys(wf.series).map((k, i) => ({ name: k, values: wf.series[k], color: palette[i], dash: i === 0 ? "dash" : i === 1 ? "dot" : "" })) });
    if (svs) {
      const keys = Object.keys(svs.series), pal = [col.b1, col.b2, col.b1, col.s1, col.s2];
      window.QCharts.lineChart($("#r-sv"), { title: "Capital base USD 10.000 (escala log)", dates: svs.dates, log: true,
        yFmt: (v) => Math.round(v / 1000) + " k", tipFmt: usd,
        series: keys.map((k, i) => ({ name: k, values: svs.series[k], color: pal[i], dash: i === 0 ? "dash" : i === 1 ? "dot" : i === 2 ? "dash" : "" })) });
    }
  }

    // ------------------------------------------------------------ ¿QUÉ ES CUÁNTICO?
  function renderQuantum() {
    const wf = R.phase2.walk_forward_bootstrap.table, sv = R.phase2.survivorship.table;
    $("#res-quantum").innerHTML = `<div class="card"><h3 style="margin-top:0">¿Qué es cuántico de verdad en este proyecto?</h3>
      ${table(["Componente", "Física cuántica", "En realidad es…"], [
        ["Superposición de ondas ψ = Σ aₖ", "No", "Análisis de Fourier clásico"],
        ["Interferencia |ψ|²", "No", "Igual que en ondas clásicas"],
        ["Circuito QAOA", "Sí (algoritmo real)", "Simulado en CPU: sin ventaja"],
        ["\"El mercado es cuántico\"", "No", "Marketing"]])}
      <p class="small muted">El mercado no es un sistema cuántico. Las herramientas compartidas (amplitudes complejas, espacios vectoriales) son álgebra lineal, y se juzgan por su desempeño fuera de muestra y con costos.</p></div>
      <div class="card"><h3 style="margin-top:0">Lo esencial de los resultados</h3><ul class="clean small">
        <li>La estrategia <b>"cuántica" de interferencia espectral pierde</b>: en walk-forward rinde ${pct(wf["Interferencia espectral (WF)"].cagr)} anual frente a ${pct(wf["Comprar y mantener"].cagr)} de comprar y mantener BTC (probabilidad de no superarlo: ${pct(wf["Interferencia espectral (WF)"].p_diff_le_0, 0)}).</li>
        <li>El clásico <b>cruce de medias tampoco gana</b> en walk-forward (${pct(wf["Cruce de medias (WF)"].cagr)} anual).</li>
        <li>El <b>sesgo de supervivencia</b> inflaba el benchmark: igual peso de las monedas que sobreviven hoy ${pct(sv["Igual peso supervivientes de hoy (fase 1)"].cagr)} anual vs. ${pct(sv["Igual peso top-20 de 2018 (point-in-time)"].cagr)} con el top 20 real de 2018.</li>
        <li>Con una app de spread ~1 %, los <b>costos</b> se comen más del 10 % anual de una estrategia que rebalancea a diario.</li></ul></div>`;
  }

  const SUB = { results: renderResults, qaoa: () => { dateLabel(); runQaoa(); }, quantum: renderQuantum };
  const done = {};
  function showSub(k) {
    for (const x of Object.keys(SUB)) $("#res-" + x).hidden = x !== k;
    document.querySelectorAll("#res-tabs button").forEach((b) => b.classList.toggle("on", b.dataset.r === k));
    if (!done[k]) { done[k] = true; SUB[k](); }
  }
  renderers.research = function () {
    $("#res-tabs").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) showSub(b.dataset.r); });
    window.QL.researchShow = showSub;
    showSub(window.QL.researchTab || "results");
  };
})();
