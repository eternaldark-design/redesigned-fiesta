/* Núcleo de la app: estado compartido, navegación, tema y pestaña Estrategias. */
(function () {
  "use strict";
  const Q = window.QCore, P = window.QL_PRICES, R = window.QL_RESULTS;
  const M = window.makeMarket(window.QL_OHLC, Q);
  const LS = window.makeLessons(M, Q, R);
  const $ = (s, el = document) => el.querySelector(s);

  // ------------------------------------------------------------ formato y utilidades compartidas
  const pct = (v, d = 1) => (Number.isFinite(v) ? (v * 100).toFixed(d).replace(".", ",") + " %" : "—");
  const num = (v, d = 2) => (Number.isFinite(v) ? v.toFixed(d).replace(".", ",") : "—");
  const usd = (v) => (Number.isFinite(v) ? "USD " + Math.round(v).toLocaleString("es-PE") : "—");
  const cls = (v) => (v > 0 ? "pos" : v < 0 ? "neg" : "");
  const css = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const colors = () => ({ s1: css("--s1"), s2: css("--s2"), s3: css("--s3"), s4: css("--s4"), b1: css("--bench"), b2: css("--bench2"), up: css("--up"), down: css("--down") });
  function table(head, rows, caption) {
    return `<div class="tablewrap"><table>${caption ? `<caption>${caption}</caption>` : ""}<thead><tr>${head.map((h) => `<th>${h}</th>`).join("")}</tr></thead>
      <tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
  }
  const store = {
    get(k, d) { try { const v = localStorage.getItem(k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* sin almacenamiento: la app sigue funcionando */ } },
  };

  // ------------------------------------------------------------ navegación (con botón Atrás de Android)
  const views = ["watch", "chart", "learn", "practice", "more", "sim", "research"];
  const TITLES = { watch: "Lista de seguimiento", chart: "", learn: "Aprender", practice: "Práctica", more: "Más",
                   sim: "Probar estrategias", research: "Investigación" };
  const TAB_OF = { sim: "more", research: "more" };
  const renderers = {};
  const rendered = {};
  let current = null;
  function go(v, push = true) {
    if (!views.includes(v)) v = "watch";
    if (sheetEl) closeSheet(true);
    for (const x of views) $("#view-" + x).classList.toggle("active", x === v);
    const tab = TAB_OF[v] || v;
    for (const b of document.querySelectorAll("#tabs button")) b.classList.toggle("active", b.dataset.view === tab);
    document.body.classList.toggle("on-chart", v === "chart");
    $("#top-title").textContent = TITLES[v];
    window.scrollTo(0, 0);
    if (v !== current && push) history.pushState({ v }, "", "#" + v);
    current = v;
    if (["watch", "chart", "learn", "practice", "more"].includes(v)) store.set("ql_view", v);
    if (!rendered[v] && renderers[v]) { rendered[v] = true; renderers[v](); }
    if (v === "chart" && window.QL.onChartShown) window.QL.onChartShown();
  }
  window.addEventListener("popstate", (e) => {
    if (sheetEl) { closeSheet(true); return; }
    const v = (e.state && e.state.v) || "watch";
    go(v, false);
  });

  // ------------------------------------------------------------ hojas inferiores
  let sheetEl = null, sheetOnClose = null;
  function sheet(title, bodyHtml, onMount, onClose) {
    if (sheetEl) closeSheet(true);
    const bd = document.createElement("div");
    bd.className = "sheet-backdrop";
    bd.innerHTML = `<div class="sheet" role="dialog" aria-label="${title}"><div class="sheet-handle"></div>
      <div class="sheet-head"><h3>${title}</h3><button class="icon-btn" data-close aria-label="Cerrar">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div>
      <div class="sheet-body">${bodyHtml}</div></div>`;
    document.body.appendChild(bd);
    sheetEl = bd; sheetOnClose = onClose || null;
    history.pushState({ v: current, sheet: true }, "");
    bd.addEventListener("click", (e) => { if (e.target === bd || e.target.closest("[data-close]")) closeSheet(); });
    if (onMount) onMount(bd.querySelector(".sheet-body"), () => closeSheet());
    return bd;
  }
  function closeSheet(fromHistory = false) {
    if (!sheetEl) return;
    sheetEl.remove(); sheetEl = null;
    const cb = sheetOnClose; sheetOnClose = null;
    if (cb) cb();
    if (!fromHistory) history.back();
  }

  // Ícono circular de cada moneda (no usa logotipos de marcas: letra + color)
  const COIN = { "BTC-USD": ["₿", "#f7931a"], "ETH-USD": ["Ξ", "#627eea"], "XRP-USD": ["X", "#4b5563"], "LTC-USD": ["Ł", "#345d9d"],
                 "ADA-USD": ["A", "#0033ad"], "EOS-USD": ["E", "#555"], "NEO-USD": ["N", "#58bf00"], "XEM-USD": ["N", "#67b2e8"] };
  const coin = (a) => { const [t, c] = COIN[a] || [a[0], "#666"]; return `<span class="coin" style="background:${c}">${t}</span>`; };

  // ------------------------------------------------------------ ESTRATEGIAS
  const STRAT_NAME = { ma_cross: "Cruce de medias", spectral: "Interferencia espectral", always_long: "Siempre largo + vol-target" };
  const PARAM_UI = {
    ma_cross: `<label class="field">Media rápida (días)<select id="p-fast">${[5, 10, 20, 50].map((v) => `<option ${v === 10 ? "selected" : ""}>${v}</option>`).join("")}</select></label>
      <label class="field">Media lenta (días)<select id="p-slow">${[50, 100, 150, 200].map((v) => `<option ${v === 50 ? "selected" : ""}>${v}</option>`).join("")}</select></label>`,
    spectral: `<label class="field">Periodos de los modos (días)<select id="p-periods"><option value="7,14,28">7 / 14 / 28</option><option value="10,20,40">10 / 20 / 40</option><option value="20,40,80" selected>20 / 40 / 80</option></select></label>
      <label class="field">Memoria (× periodo)<select id="p-memory"><option>1.5</option><option>2</option><option selected>3</option></select></label>
      <label class="field">Umbral de entrada θ<select id="p-thr"><option selected>0</option><option>0.25</option><option>0.5</option></select></label>
      <label class="field">Coherencia mínima V<select id="p-vmin"><option selected>0</option><option>0.5</option><option>0.8</option></select></label>
      <label class="check"><input type="checkbox" id="p-trend"> Solo con tendencia alcista</label>`,
    always_long: `<p class="small muted" style="grid-column:1/-1;margin:0">Siempre invertido, con el tamaño ajustado a 40 % de volatilidad. Separa el efecto del timing del efecto del tamaño de posición.</p>`,
  };
  const periods = R.phase1.periods;
  const PERIODS = [
    { id: "full", label: "Todo (2018→)", from: P.dates[0] },
    { id: "train", label: "Entrenamiento", from: periods.train[0], to: periods.train[1] },
    { id: "val", label: "Validación", from: periods.validation[0], to: periods.validation[1] },
    { id: "test", label: "Prueba (2024-09→)", from: periods.test[0] },
    { id: "1y", label: "Último año", from: P.dates[P.dates.length - 366] },
  ];
  let period = "test";
  const idx = (date) => { const i = P.dates.findIndex((d) => d >= date); return i < 0 ? P.dates.length - 1 : i; };

  function readParams(strat) {
    if (strat === "ma_cross") return { fast: +$("#p-fast").value, slow: +$("#p-slow").value };
    if (strat === "spectral") return { periods: $("#p-periods").value.split(",").map(Number), memory: +$("#p-memory").value,
      entry_threshold: +$("#p-thr").value, min_coherence: +$("#p-vmin").value, trend_filter: $("#p-trend").checked };
    return {};
  }

  /** Entradas y salidas (cambios entre 0 y >0 en el peso mantenido) como marcadores sobre las velas. */
  function tradeMarkers(res, dates, from, to) {
    const out = [];
    for (const x of res.trades) {
      if (x.t < from || x.t > to || x.t === 0) continue;
      const entry = res.weights[x.t] > 1e-9 && res.weights[x.t - 1] < 1e-9;
      const exit = res.weights[x.t] < 1e-9;
      if (!entry && !exit) continue;
      out.push({ date: dates[x.t - 1], position: entry ? "belowBar" : "aboveBar", shape: entry ? "arrowUp" : "arrowDown",
                 color: entry ? css("--up") : css("--down"), text: entry ? "C" : "V" });
    }
    return out;
  }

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
    const start = Math.max(from - 1, 0);
    const sig = Q.STRATEGIES[strat](p, params).map((s, t) => (t < start ? 0 : s));
    const cfg = { cost_model: cost, initial_capital: capital };
    const res = Q.runBacktest(p, sig, cfg, asset);
    const bh = Q.buyAndHold(p.slice(start, to + 1), cfg, asset);
    const ms = Q.metrics(res, from, to), mb = Q.metrics(bh, from - start, to - start);
    const dSlice = dates.slice(start, to + 1), eqS = res.equity.slice(start, to + 1);
    const col = colors(), name = STRAT_NAME[strat];
    const beat = ms.cagr > mb.cagr, beatS = ms.sharpe > mb.sharpe;
    const verdict = `En <b>${per.label.toLowerCase()}</b> (${dSlice[0]} → ${dSlice[dSlice.length - 1]}), ${name} rindió <b class="${cls(ms.cagr)}">${pct(ms.cagr)}</b> anual
      frente a <b class="${cls(mb.cagr)}">${pct(mb.cagr)}</b> de comprar y mantener ${asset.replace("-USD", "")}.
      ${beat ? "Ganó en retorno" : "Perdió en retorno"}${beatS === beat ? " y en Sharpe" : beatS ? ", pero ganó en Sharpe (retorno por unidad de riesgo)" : ", aunque perdió en Sharpe"}.`;
    const tr = res.trades.filter((x) => x.t >= from && x.t <= to);
    const events = tr.filter((x) => res.weights[x.t] < 1e-9 || (x.t > 0 && res.weights[x.t - 1] < 1e-9));
    const smaOverlays = strat === "ma_cross" ? [params.fast, params.slow].map((d) => "sma" + d) : [];

    out.innerHTML = `<div class="card"><span class="tag hypo">Hipotético · backtest</span>
      <p>${verdict}</p>
      <div class="kpis">
        <div class="kpi"><div class="k">Capital final</div><div class="v">${usd(eqS[eqS.length - 1])}</div><div class="d">Comprar y mantener: ${usd(bh.equity[bh.equity.length - 1])}</div></div>
        <div class="kpi"><div class="k">Sharpe</div><div class="v">${num(ms.sharpe)}</div><div class="d">Comprar y mantener: ${num(mb.sharpe)}</div></div>
        <div class="kpi"><div class="k">Peor caída</div><div class="v neg">${pct(ms.max_drawdown, 0)}</div><div class="d">Comprar y mantener: ${pct(mb.max_drawdown, 0)}</div></div>
        <div class="kpi"><div class="k">Costos pagados</div><div class="v">${pct(ms.cost_drag_annual)}/año</div><div class="d">${ms.n_trades} operaciones · invertido ${pct(ms.exposure_time, 0)} del tiempo</div></div>
      </div>
      <h3>Dónde entró (C) y salió (V)</h3>
      <div id="sim-candles" class="chart-box"></div>
      <p class="small muted">Desliza y pellizca el gráfico para moverte. Cada flecha marca el cierre en que se decidió la operación${smaOverlays.length ? "; las líneas son las medias de la estrategia" : ""}.</p>
      <div id="ch-eq"></div><div id="ch-dd"></div>
      <p class="small muted">Un solo backtest no prueba nada: con muchos parámetros, alguno siempre "gana" por azar. Mira el walk-forward y el PBO en <b>Investigación</b>.</p></div>
      <div class="card"><h3 style="margin-top:0">Métricas del período</h3>${table(["", name, "Comprar y mantener"],
        [["Retorno total", pct(ms.total_return), pct(mb.total_return)], ["Retorno anual (CAGR)", pct(ms.cagr), pct(mb.cagr)],
         ["Volatilidad anual", pct(ms.ann_vol), pct(mb.ann_vol)], ["Sharpe", num(ms.sharpe), num(mb.sharpe)],
         ["Máxima caída", pct(ms.max_drawdown), pct(mb.max_drawdown)], ["Operaciones", ms.n_trades, 1],
         ["Tiempo invertido", pct(ms.exposure_time, 0), "100 %"], ["Costos por año", pct(ms.cost_drag_annual, 2), "—"]])}
        <p class="small muted">Costos: ${Q.COST_PRESETS[cost].label} (supuesto ilustrativo; verifica las tarifas reales de tu exchange).</p></div>
      <div class="card"><h3 style="margin-top:0">Operaciones de ejemplo <span class="tag hypo">Hipotéticas</span></h3>
        <p class="small muted">Últimas entradas y salidas (${events.length} en total, más ${tr.length - events.length} ajustes diarios de tamaño por volatilidad). Cierre diario a las 00:00 UTC = 19:00 en Lima.</p>
        ${events.length ? table(["Fecha", "Acción", "Precio", "Peso", "Monto aprox."], events.slice(-10).reverse().map((x) => {
          const entry = res.weights[x.t] > 1e-9;
          return [dates[Math.max(0, x.t - 1)], entry ? '<span class="up">Compra</span>' : '<span class="down">Venta</span>',
                  M.fmtPx(x.price), pct(res.weights[x.t], 0), usd(Math.abs(x.delta) * (x.t > 0 ? res.equity[x.t - 1] : capital))];
        })) : `<p class="small">No hubo entradas ni salidas en este período.</p>`}</div>
      ${strat === "spectral" ? `<div class="card"><h3 style="margin-top:0">Dentro del modelo "cuántico"</h3>
        <p class="small muted">x(t) = desviación del precio respecto de su tendencia. Re ψ(t) = suma de los modos oscilantes que el modelo cree ver. Si Re ψ anticipara los giros de x, habría ciclos aprovechables.</p>
        <div id="ch-psi"></div><div id="ch-vis"></div></div>` : ""}`;

    const tv = window.TV.create($("#sim-candles"), M, { height: 300 });
    tv.load({ asset, tf: "D", from: dates[from], to: dates[to], overlays: smaOverlays, markers: tradeMarkers(res, dates, from, to) });
    const fmtUsd = (v) => (v >= 1000 ? Math.round(v / 1000) + " k" : Math.round(v).toString());
    window.QCharts.lineChart($("#ch-eq"), { title: "Capital (USD, escala logarítmica)", dates: dSlice, log: true, yFmt: fmtUsd, tipFmt: usd,
      series: [{ name, values: eqS, color: col.s1 }, { name: "Comprar y mantener", values: bh.equity, color: col.b1, dash: "dash" }] });
    window.QCharts.lineChart($("#ch-dd"), { title: "Caída desde el máximo", dates: dSlice, height: 150, yFmt: (v) => Math.round(v * 100) + " %", tipFmt: (v) => pct(v),
      series: [{ name, values: Q.drawdown(eqS), color: col.s1 }, { name: "Comprar y mantener", values: Q.drawdown(bh.equity), color: col.b1, dash: "dash" }] });
    if (strat === "spectral") {
      const d = Q.spectralDecompose(p, params), a = Math.max(start, to - 364);
      window.QCharts.lineChart($("#ch-psi"), { title: "Desviación x(t) vs. superposición Re ψ(t) (último año del período)", dates: dates.slice(a, to + 1), height: 180, zeroLine: true,
        yFmt: (v) => (v * 100).toFixed(0) + " %", tipFmt: (v) => pct(v),
        series: [{ name: "x(t) real", values: d.x.slice(a, to + 1), color: col.b1 }, { name: "Re ψ(t) modelo", values: d.psi.slice(a, to + 1), color: col.s2 }] });
      window.QCharts.lineChart($("#ch-vis"), { title: "Visibilidad de interferencia V (0 = destructiva, 1 = constructiva)", dates: dates.slice(a, to + 1), height: 140,
        yFmt: (v) => v.toFixed(2), tipFmt: (v) => num(v), series: [{ name: "V", values: d.visibility.slice(a, to + 1), color: col.s4 }] });
    }
  }

  function initSim() {
    $("#sim-period").innerHTML = PERIODS.map((p) => `<button data-p="${p.id}" class="${p.id === period ? "on" : ""}">${p.label}</button>`).join("");
    $("#sim-period").addEventListener("click", (e) => {
      const b = e.target.closest("button"); if (!b) return;
      period = b.dataset.p;
      document.querySelectorAll("#sim-period button").forEach((x) => x.classList.toggle("on", x === b));
    });
    $("#sim-cost").innerHTML = Object.entries(Q.COST_PRESETS).map(([k, v]) => `<option value="${k}" ${k === "global_exchange_taker" ? "selected" : ""}>${v.label}</option>`).join("");
    const renderParams = () => { $("#sim-params").innerHTML = PARAM_UI[$("#sim-strategy").value]; };
    $("#sim-strategy").addEventListener("change", renderParams);
    renderParams();
    $("#sim-run").addEventListener("click", () => { $("#sim-out").innerHTML = '<p class="spinner">Calculando…</p>'; setTimeout(runSim, 20); });
    runSim();
  }
  renderers.sim = initSim;

  // ------------------------------------------------------------ arranque
  function start() {
    document.querySelectorAll("#tabs button").forEach((b) => b.addEventListener("click", () => go(b.dataset.view)));
    document.querySelectorAll("[data-back]").forEach((b) => b.addEventListener("click", () => history.back()));
    $("#btn-theme").addEventListener("click", () => {
      const next = document.documentElement.getAttribute("data-theme") === "light" ? "dark" : "light";
      try { localStorage.setItem("ql_theme", next); } catch (e) { /* sin almacenamiento */ }
      // Los gráficos leen los colores al crearse: se recarga la app (vuelve a la misma pestaña)
      location.reload();
    });
    $("#about-data").innerHTML = `<b>Datos:</b> ${P.source}. Velas diarias desde ${P.dates[0]} hasta ${P.dates[P.dates.length - 1]}, empaquetadas en la app (no se actualizan solas).`;
    $("#btn-about").addEventListener("click", () => { $("#about").hidden = false; });
    window.QL.showAbout = () => { $("#about").hidden = false; };
    $("#about-close").addEventListener("click", () => { $("#about").hidden = true; });
    $("#about").addEventListener("click", (e) => { if (e.target.id === "about") $("#about").hidden = true; });
    const fromHash = (location.hash || "").slice(1);
    const first = views.includes(fromHash) ? fromHash : store.get("ql_view", "watch");
    history.replaceState({ v: first }, "", "#" + first);
    current = null;
    go(first, false);
  }

  window.QL = { Q, M, P, R, LS, $, pct, num, usd, cls, css, colors, table, store, renderers, go, start, tradeMarkers, sheet, closeSheet, coin };
})();
