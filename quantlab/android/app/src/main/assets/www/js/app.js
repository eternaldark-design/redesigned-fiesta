/* Lógica de pantallas de la app quantlab. Todo corre localmente, sin red. */
(function () {
  "use strict";
  const Q = window.QCore, C = window.QCharts;
  const P = window.QL_PRICES, R = window.QL_RESULTS;
  const $ = (s) => document.querySelector(s);

  // ------------------------------------------------------------ tema y navegación
  const qs = new URLSearchParams(location.search);
  if (qs.get("theme")) document.documentElement.setAttribute("data-theme", qs.get("theme"));
  const views = ["home", "sim", "qaoa", "results"];
  const rendered = {};
  function go(v) {
    if (!views.includes(v)) v = "home";
    for (const x of views) $("#view-" + x).classList.toggle("active", x === v);
    for (const b of document.querySelectorAll("#tabs button")) b.classList.toggle("active", b.dataset.view === v);
    window.scrollTo(0, 0);
    if (!rendered[v]) { rendered[v] = true; ({ sim: runSim, qaoa: runQaoa, results: renderResults })[v]?.(); }
  }
  document.querySelectorAll("#tabs button").forEach((b) => b.addEventListener("click", () => { history.replaceState(null, "", location.pathname + location.search + "#" + b.dataset.view); go(b.dataset.view); }));

  // ------------------------------------------------------------ formato
  const pct = (v, d = 1) => (Number.isFinite(v) ? (v * 100).toFixed(d).replace(".", ",") + " %" : "—");
  const num = (v, d = 2) => (Number.isFinite(v) ? v.toFixed(d).replace(".", ",") : "—");
  const usd = (v) => (Number.isFinite(v) ? "USD " + Math.round(v).toLocaleString("es-PE") : "—");
  const cls = (v) => (v > 0 ? "pos" : v < 0 ? "neg" : "");
  const colors = () => ({ s1: C.cssVar("--s1"), s2: C.cssVar("--s2"), s3: C.cssVar("--s3"), s4: C.cssVar("--s4"),
                          b1: C.cssVar("--bench"), b2: C.cssVar("--bench2") });
  function table(head, rows, caption) {
    return `<div class="tablewrap"><table>${caption ? `<caption>${caption}</caption>` : ""}<thead><tr>${head.map((h) => `<th>${h}</th>`).join("")}</tr></thead>
      <tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
  }
  const idx = (date) => { const i = P.dates.findIndex((d) => d >= date); return i < 0 ? P.dates.length - 1 : i; };

  // ------------------------------------------------------------ INICIO
  (function home() {
    const wf = R.phase2.walk_forward_bootstrap.table;
    const sv = R.phase2.survivorship.table;
    const li = [
      `La estrategia <b>"cuántica" de interferencia espectral pierde</b>: en walk-forward rinde ${pct(wf["Interferencia espectral (WF)"].cagr)} anual frente a ${pct(wf["Comprar y mantener"].cagr)} de comprar y mantener BTC (probabilidad de no superarlo: ${pct(wf["Interferencia espectral (WF)"].p_diff_le_0, 0)}).`,
      `El clásico <b>cruce de medias tampoco gana</b> en walk-forward (${pct(wf["Cruce de medias (WF)"].cagr)} anual).`,
      `El <b>sesgo de supervivencia</b> inflaba el benchmark: igual peso de las monedas que sobreviven hoy ${pct(sv["Igual peso supervivientes de hoy (fase 1)"].cagr)} anual vs. ${pct(sv["Igual peso top-20 de 2018 (point-in-time)"].cagr)} con el top 20 real de 2018.`,
      `Con una app de spread ~1 %, los <b>costos</b> se comen más del 10 % anual de una estrategia que rebalancea a diario.`,
    ];
    $("#home-findings").innerHTML = li.map((x) => `<li>${x}</li>`).join("");
    $("#data-source").textContent = `Datos: ${P.source}. Último dato: ${P.dates[P.dates.length - 1]}. Empaquetados en la app (no se actualizan solos).`;
  })();

  // ------------------------------------------------------------ SIMULADOR
  const periods = R.phase1.periods;
  const PERIODS = [
    { id: "full", label: "Todo (2018→)", from: P.dates[0] },
    { id: "train", label: "Entrenamiento", from: periods.train[0], to: periods.train[1] },
    { id: "val", label: "Validación", from: periods.validation[0], to: periods.validation[1] },
    { id: "test", label: "Prueba (2024-09→)", from: periods.test[0] },
    { id: "1y", label: "Último año", from: P.dates[P.dates.length - 366] },
  ];
  let period = "test";
  $("#sim-period").innerHTML = PERIODS.map((p) => `<button data-p="${p.id}" class="${p.id === period ? "on" : ""}">${p.label}</button>`).join("");
  $("#sim-period").addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    period = b.dataset.p;
    document.querySelectorAll("#sim-period button").forEach((x) => x.classList.toggle("on", x === b));
  });
  $("#sim-cost").innerHTML = Object.entries(Q.COST_PRESETS).map(([k, v]) =>
    `<option value="${k}" ${k === "global_exchange_taker" ? "selected" : ""}>${v.label}</option>`).join("");

  const PARAM_UI = {
    ma_cross: `<label class="field">Media rápida (días)<select id="p-fast">${[5, 10, 20, 50].map((v) => `<option ${v === 10 ? "selected" : ""}>${v}</option>`).join("")}</select></label>
      <label class="field">Media lenta (días)<select id="p-slow">${[50, 100, 150, 200].map((v) => `<option ${v === 50 ? "selected" : ""}>${v}</option>`).join("")}</select></label>`,
    spectral: `<label class="field">Periodos de los modos (días)<select id="p-periods">
        <option value="7,14,28">7 / 14 / 28</option><option value="10,20,40">10 / 20 / 40</option><option value="20,40,80" selected>20 / 40 / 80</option></select></label>
      <label class="field">Memoria (× periodo)<select id="p-memory"><option>1.5</option><option>2</option><option selected>3</option></select></label>
      <label class="field">Umbral de entrada θ<select id="p-thr"><option selected>0</option><option>0.25</option><option>0.5</option></select></label>
      <label class="field">Coherencia mínima V<select id="p-vmin"><option selected>0</option><option>0.5</option><option>0.8</option></select></label>
      <label class="check"><input type="checkbox" id="p-trend"> Solo con tendencia alcista</label>`,
    always_long: `<p class="small muted" style="grid-column:1/-1;margin:0">Siempre invertido, con el tamaño ajustado a 40 % de volatilidad. Sirve para separar el efecto del timing del efecto del tamaño de posición.</p>`,
  };
  function renderParams() { $("#sim-params").innerHTML = PARAM_UI[$("#sim-strategy").value]; }
  $("#sim-strategy").addEventListener("change", renderParams);
  renderParams();

  function readParams(strat) {
    if (strat === "ma_cross") return { fast: +$("#p-fast").value, slow: +$("#p-slow").value };
    if (strat === "spectral") return { periods: $("#p-periods").value.split(",").map(Number), memory: +$("#p-memory").value,
      entry_threshold: +$("#p-thr").value, min_coherence: +$("#p-vmin").value, trend_filter: $("#p-trend").checked };
    return {};
  }
  const STRAT_NAME = { ma_cross: "Cruce de medias", spectral: "Interferencia espectral", always_long: "Siempre largo + vol-target" };

  function runSim() {
    const out = $("#sim-out");
    const asset = $("#sim-asset").value, strat = $("#sim-strategy").value, cost = $("#sim-cost").value;
    const capital = Math.max(100, +$("#sim-capital").value || 10000);
    let params;
    try { params = readParams(strat); if (strat === "ma_cross" && params.fast >= params.slow) throw new Error("La media rápida debe ser menor que la lenta."); }
    catch (e) { out.innerHTML = `<div class="warn">${e.message}</div>`; return; }
    const p = P.series[asset], dates = P.dates, n = p.length;
    const per = PERIODS.find((x) => x.id === period);
    const from = idx(per.from), to = per.to ? idx(per.to) : n - 1;
    const start = Math.max(from - 1, 0); // la decisión del cierre anterior se ejecuta en `from`

    // Señales con TODO el historial previo (son causales), pero sin posición antes del período
    const sig = Q.STRATEGIES[strat](p, params).map((s, t) => (t < start ? 0 : s));
    const cfg = { cost_model: cost, initial_capital: capital };
    const res = Q.runBacktest(p, sig, cfg, asset);
    const pSlice = p.slice(start, to + 1);
    const bh = Q.buyAndHold(pSlice, cfg, asset);
    const ms = Q.metrics(res, from, to);
    const mb = Q.metrics(bh, from - start, to - start);

    const dSlice = dates.slice(start, to + 1);
    const eqS = res.equity.slice(start, to + 1);
    const col = colors();
    const name = STRAT_NAME[strat];
    const beat = ms.cagr > mb.cagr, beatS = ms.sharpe > mb.sharpe;
    const verdict = `En <b>${per.label.toLowerCase()}</b> (${dSlice[0]} → ${dSlice[dSlice.length - 1]}), ${name} rindió <b class="${cls(ms.cagr)}">${pct(ms.cagr)}</b> anual
      frente a <b class="${cls(mb.cagr)}">${pct(mb.cagr)}</b> de comprar y mantener ${asset.replace("-USD", "")}.
      ${beat ? "Ganó en retorno" : "Perdió en retorno"}${beatS === beat ? (beat ? " y en Sharpe" : " y en Sharpe") : beatS ? ", pero ganó en Sharpe (retorno por unidad de riesgo)" : ", aunque perdió en Sharpe"}.`;

    let html = `<div class="card"><span class="tag hypo">Hipotético · backtest</span>
      <p class="verdict">${verdict}</p>
      <div class="kpis">
        <div class="kpi"><div class="k">Capital final</div><div class="v">${usd(eqS[eqS.length - 1])}</div><div class="d">Comprar y mantener: ${usd(bh.equity[bh.equity.length - 1])}</div></div>
        <div class="kpi"><div class="k">Sharpe</div><div class="v">${num(ms.sharpe)}</div><div class="d">Comprar y mantener: ${num(mb.sharpe)}</div></div>
        <div class="kpi"><div class="k">Peor caída</div><div class="v neg">${pct(ms.max_drawdown, 0)}</div><div class="d">Comprar y mantener: ${pct(mb.max_drawdown, 0)}</div></div>
        <div class="kpi"><div class="k">Costos pagados</div><div class="v">${pct(ms.cost_drag_annual)}/año</div><div class="d">${ms.n_trades} operaciones · invertido ${pct(ms.exposure_time, 0)} del tiempo</div></div>
      </div>
      <p class="small muted">Un solo backtest no prueba nada: con muchos parámetros, alguno siempre "gana" por azar.
        Mira el walk-forward y el PBO en <b>Resultados</b>.</p>
      <div id="ch-eq"></div><div id="ch-dd"></div></div>`;

    html += `<div class="card"><h3 style="margin-top:0">Métricas del período</h3>${table(
      ["", name, "Comprar y mantener"],
      [["Retorno total", pct(ms.total_return), pct(mb.total_return)], ["Retorno anual (CAGR)", pct(ms.cagr), pct(mb.cagr)],
       ["Volatilidad anual", pct(ms.ann_vol), pct(mb.ann_vol)], ["Sharpe", num(ms.sharpe), num(mb.sharpe)],
       ["Máxima caída", pct(ms.max_drawdown), pct(mb.max_drawdown)], ["Operaciones", ms.n_trades, 1],
       ["Tiempo invertido", pct(ms.exposure_time, 0), "100 %"], ["Costos por año", pct(ms.cost_drag_annual, 2), "—"]])}
      <p class="small muted">Costos: ${Q.COST_PRESETS[cost].label} (supuesto ilustrativo; verifica las tarifas reales de tu exchange).</p></div>`;

    // Operaciones de ejemplo
    const tr = res.trades.filter((x) => x.t >= from && x.t <= to);
    const events = tr.filter((x) => res.weights[x.t] < 1e-9 || (x.t > 0 && res.weights[x.t - 1] < 1e-9));
    const shown = events.slice(-10).reverse();
    const scale = 1; // la cuenta empieza con `capital` en el inicio del período
    html += `<div class="card"><h3 style="margin-top:0">Operaciones de ejemplo <span class="tag hypo">Hipotéticas</span></h3>
      <p class="small muted">Últimas entradas y salidas simuladas en el período (${events.length} en total, más ${tr.length - events.length} ajustes diarios de tamaño por volatilidad).
        La operación se ejecuta al cierre del día de la señal (00:00 UTC = 19:00 en Lima).</p>
      ${shown.length ? table(["Fecha", "Acción", "Precio", "Peso tras operar", "Monto aprox."], shown.map((x) => {
        const entry = res.weights[x.t] > 1e-9;
        const eqBefore = x.t > 0 ? res.equity[x.t - 1] * scale : capital;
        return [dates[Math.max(0, x.t - 1)], entry ? '<span class="pos">Compra</span>' : '<span class="neg">Venta</span>',
                "USD " + x.price.toLocaleString("es-PE", { maximumFractionDigits: 2 }), pct(res.weights[x.t], 0), usd(Math.abs(x.delta) * eqBefore)];
      })) : `<p class="small">No hubo entradas ni salidas en este período.</p>`}</div>`;

    if (strat === "spectral") html += `<div class="card"><h3 style="margin-top:0">Dentro del modelo "cuántico"</h3>
      <p class="small muted">x(t) = desviación del precio respecto de su tendencia. Re ψ(t) = suma de los modos oscilantes que el modelo cree ver.
      Si Re ψ siguiera de cerca a x y anticipara sus giros, habría ciclos aprovechables. Desliza el dedo para comparar.</p>
      <div id="ch-psi"></div><div id="ch-vis"></div></div>`;
    out.innerHTML = html;

    const fmtUsd = (v) => (v >= 1000 ? Math.round(v / 1000) + " k" : Math.round(v).toString());
    C.lineChart($("#ch-eq"), { title: "Capital (USD, escala logarítmica)", dates: dSlice, log: true, yFmt: fmtUsd, tipFmt: usd,
      series: [{ name, values: eqS, color: col.s1 }, { name: "Comprar y mantener", values: bh.equity, color: col.b1, dash: "dash" }] });
    const ddS = Q.drawdown(eqS), ddB = Q.drawdown(bh.equity);
    C.lineChart($("#ch-dd"), { title: "Caída desde el máximo", dates: dSlice, height: 150, yFmt: (v) => Math.round(v * 100) + " %", tipFmt: (v) => pct(v),
      series: [{ name, values: ddS, color: col.s1 }, { name: "Comprar y mantener", values: ddB, color: col.b1, dash: "dash" }] });
    if (strat === "spectral") {
      const d = Q.spectralDecompose(p, params);
      const a = Math.max(start, to - 364);
      C.lineChart($("#ch-psi"), { title: "Desviación x(t) vs. superposición Re ψ(t) (último año del período)", dates: dates.slice(a, to + 1), height: 180, zeroLine: true,
        yFmt: (v) => (v * 100).toFixed(0) + " %", tipFmt: (v) => pct(v),
        series: [{ name: "x(t) real", values: d.x.slice(a, to + 1), color: col.b1 }, { name: "Re ψ(t) modelo", values: d.psi.slice(a, to + 1), color: col.s2 }] });
      C.lineChart($("#ch-vis"), { title: "Visibilidad de interferencia V (0 = destructiva, 1 = constructiva)", dates: dates.slice(a, to + 1), height: 140,
        yFmt: (v) => v.toFixed(2), tipFmt: (v) => num(v), series: [{ name: "V", values: d.visibility.slice(a, to + 1), color: col.s4 }] });
    }
  }
  $("#sim-run").addEventListener("click", () => { $("#sim-out").innerHTML = '<p class="spinner">Calculando…</p>'; setTimeout(runSim, 20); });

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
    const out = $("#res-out");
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
    if (wf) C.lineChart($("#r-wf"), { title: "Capital base USD 10.000 (escala log)", dates: wf.dates, log: true,
      yFmt: (v) => Math.round(v / 1000) + " k", tipFmt: usd,
      series: Object.keys(wf.series).map((k, i) => ({ name: k, values: wf.series[k], color: palette[i], dash: i === 0 ? "dash" : i === 1 ? "dot" : "" })) });
    if (svs) {
      const keys = Object.keys(svs.series), pal = [col.b1, col.b2, col.b1, col.s1, col.s2];
      C.lineChart($("#r-sv"), { title: "Capital base USD 10.000 (escala log)", dates: svs.dates, log: true,
        yFmt: (v) => Math.round(v / 1000) + " k", tipFmt: usd,
        series: keys.map((k, i) => ({ name: k, values: svs.series[k], color: pal[i], dash: i === 0 ? "dash" : i === 1 ? "dot" : i === 2 ? "dash" : "" })) });
    }
  }

  // Arranque
  go((location.hash || "#home").slice(1));
})();
