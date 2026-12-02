/* Pestaña Gráfico: pantalla completa al estilo de una plataforma de gráficos financieros. */
(function () {
  "use strict";
  const { Q, M, R, $, store, css, renderers, sheet, coin } = window.QL;
  const SPEC = R.phase1.spectral_best_params;

  const TYPES = [
    ["candles", "Velas", '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M7 3v18M17 3v18"/><rect x="5" y="7" width="4" height="8" fill="currentColor"/><rect x="15" y="9" width="4" height="7" fill="currentColor"/></svg>'],
    ["hollow", "Velas huecas", '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M7 3v18M17 3v18"/><rect x="5" y="7" width="4" height="8" fill="var(--bg)"/><rect x="15" y="9" width="4" height="7" fill="currentColor"/></svg>'],
    ["bars", "Barras", '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M7 4v16M4 8h3M7 15h3M17 4v16M14 12h3M17 7h3"/></svg>'],
    ["line", "Línea", '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M3 17l5-6 4 3 8-9"/></svg>'],
    ["area", "Área", '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M3 17l5-6 4 3 8-9v15H3z" fill="currentColor" fill-opacity=".25"/></svg>'],
    ["ha", "Heikin Ashi", '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M7 4v16M17 4v16"/><rect x="5" y="8" width="4" height="7" rx="2" fill="currentColor"/><rect x="15" y="6" width="4" height="8" rx="2"/></svg>'],
  ];
  const INDICATORS = [
    { id: "sma20", name: "Media móvil simple (20)", help: "Promedio de los últimos 20 cierres. Suaviza el ruido y sigue la tendencia con retraso." },
    { id: "sma50", name: "Media móvil simple (50)", help: "Promedio de 50 cierres: tendencia de mediano plazo. Sus cruces con la de 20 se llaman cruce alcista o bajista." },
    { id: "ema20", name: "Media móvil exponencial (20)", help: "Como la simple, pero da más peso a los cierres recientes: reacciona antes." },
    { id: "bb", name: "Bandas de Bollinger (20, 2)", help: "Media de 20 ± 2 desviaciones estándar. Se ensanchan con la volatilidad. Tocar una banda no es, por sí solo, una señal." },
    { id: "vol", name: "Volumen", help: "Cuánto se negoció en cada vela. Verde si la vela cerró al alza, roja si cerró a la baja." },
    { id: "rsi", name: "Índice de fuerza relativa (RSI 14)", help: "Oscila entre 0 y 100. Más de 70 se llama 'sobrecompra' y menos de 30 'sobreventa'. Mira en Aprender qué dicen los datos sobre su utilidad." },
    { id: "macd", name: "MACD (12, 26, 9)", help: "Diferencia entre las medias exponenciales de 12 y 26; la línea de señal es su media de 9. El histograma es la diferencia entre ambas." },
  ];
  const STRATS = [
    { id: "sig_ma", name: "Señales: cruce de medias 20/50", help: "Compra cuando la media de 20 cruza por encima de la de 50 y vende al revés. Solo en diario. En walk-forward no superó a comprar y mantener." },
    { id: "sig_spec", name: "Señales: interferencia espectral", help: "La estrategia 'cuántica' del proyecto (análisis de Fourier con notación de ondas). Solo en diario. Perdió frente a comprar y mantener." },
  ];
  const RANGES = [["1M", 30], ["3M", 91], ["6M", 182], ["YTD", "ytd"], ["1A", 365], ["3A", 1095], ["Todo", "all"]];

  let st = Object.assign({ asset: "BTC-USD", tf: "D", type: "candles", ind: ["vol"], range: "6M", draw: {} }, store.get("ql_chart2", {}));
  let tv = null, drawing = false, selIdx = null;
  const save = () => store.set("ql_chart2", st);

  // ------------------------------------------------------------ cabecera y herramientas
  function renderHead() {
    const q = M.quote(st.asset);
    $("#c-sym").innerHTML = `${coin(st.asset)}<b>${M.ticker(st.asset)}</b><span class="caret">▾</span>`;
    $("#c-quote").innerHTML = `<b>${M.fmtPx(q.last)}</b><div class="chg ${q.chg >= 0 ? "up" : "down"}">${q.chg >= 0 ? "+" : "−"}${M.fmtPx(Math.abs(q.chg))} (${M.fmtPct(q.pct, 2)})</div>`;
    const t = TYPES.find((x) => x[0] === st.type);
    $("#c-tools").innerHTML = ["D", "W", "M"].map((tf) => `<button class="tool ${st.tf === tf ? "on" : ""}" data-tf="${tf}">${window.TV.TF_LABEL[tf]}</button>`).join("")
      + `<span class="tool-sep"></span><button class="tool" id="t-type" aria-label="Tipo de gráfico">${t[2]}</button>`
      + `<button class="tool" id="t-ind"><span class="fx">ƒx</span> Indicadores</button><span class="tool-sep"></span>`
      + `<button class="tool ${drawing ? "on" : ""}" id="t-draw" aria-label="Línea horizontal"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M3 12h18"/><circle cx="7" cy="12" r="2" fill="currentColor"/><circle cx="17" cy="12" r="2" fill="currentColor"/></svg></button>`
      + `<button class="tool" id="t-clear" aria-label="Borrar dibujos"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/></svg></button>`;
    $("#c-range").innerHTML = RANGES.map(([k]) => `<button data-r="${k}" class="${st.range === k ? "on" : ""}">${k}</button>`).join("");
  }

  function chartHeight() {
    const used = ["#c-sym", "#c-tools", "#c-range", "#c-pill"].reduce((a, sel) => a + ($(sel).closest(".chart-head") || $(sel)).getBoundingClientRect().height, 0);
    const nav = $("#tabs").getBoundingClientRect().height;
    return Math.max(260, Math.round(window.innerHeight - used - nav - 2));
  }

  function rangeFrom() {
    const s = M.series(st.asset, st.tf), lastDate = s.dates[s.n - 1];
    const r = RANGES.find((x) => x[0] === st.range)[1];
    if (r === "all") return s.dates[0];
    if (r === "ytd") return lastDate.slice(0, 4) + "-01-01";
    const d = new Date(lastDate + "T00:00:00Z"); d.setUTCDate(d.getUTCDate() - r);
    return d.toISOString().slice(0, 10);
  }

  function signals(kind) {
    const c = M.series(st.asset, "D").c;
    return kind === "sig_ma" ? Q.maCross(c, { fast: 20, slow: 50 })
      : Q.spectral(c, { periods: SPEC.periods, memory: SPEC.memory, entry_threshold: SPEC.entry_threshold, trend_filter: SPEC.trend_filter });
  }
  function markers() {
    if (st.tf !== "D") return [];
    const s = M.series(st.asset, "D"), out = [];
    for (const k of ["sig_ma", "sig_spec"]) {
      if (!st.ind.includes(k)) continue;
      const sig = signals(k), tag = k === "sig_ma" ? "MA" : "ψ";
      for (let t = 1; t < sig.length; t++) {
        if (sig[t] === 1 && sig[t - 1] === 0) out.push({ date: s.dates[t], position: "belowBar", shape: "arrowUp", color: css("--accent"), text: tag + " Compra" });
        if (sig[t] === 0 && sig[t - 1] === 1) out.push({ date: s.dates[t], position: "aboveBar", shape: "arrowDown", color: css("--down"), text: tag + " Venta" });
      }
    }
    return out;
  }

  function draw() {
    save();
    renderHead();
    const s = M.series(st.asset, st.tf);
    if (!tv) {
      tv = window.TV.create($("#c-chart"), M, { height: chartHeight });
      tv.onSelect((i) => { selIdx = i; pill(); });
    }
    tv.load({ asset: st.asset, tf: st.tf, type: st.type, watermark: true, from: rangeFrom(),
              overlays: st.ind.filter((x) => !x.startsWith("sig_")), markers: markers(), drawings: st.draw[st.asset] || [] });
    selIdx = s.n - 1;
    pill();
  }

  // ------------------------------------------------------------ explicación de la vela
  function pill() {
    const e = M.explain(st.asset, selIdx, st.tf);
    const chg = selIdx > 0 ? M.series(st.asset, st.tf).c[selIdx] / M.series(st.asset, st.tf).c[selIdx - 1] - 1 : 0;
    $("#c-pill").innerHTML = `<span><b>${e.date}</b> · <span class="${e.bullish ? "up" : "down"}">${e.shape.name}</span> · ${M.fmtPct(chg, 2)}</span><span class="go">Explicar ›</span>`;
  }
  function miniCandle(e) {
    const H = 54, pad = 3, lo = e.l, span = e.h - e.l || 1;
    const y = (v) => pad + (1 - (v - lo) / span) * (H - 2 * pad);
    const c = e.bullish ? css("--up") : css("--down"), top = y(Math.max(e.o, e.c)), bot = y(Math.min(e.o, e.c));
    return `<svg class="mini-candle" viewBox="0 0 34 ${H}" aria-hidden="true"><line x1="17" x2="17" y1="${y(e.h)}" y2="${y(e.l)}" stroke="${c}" stroke-width="2"/><rect x="9" y="${top}" width="16" height="${Math.max(2, bot - top)}" rx="1" fill="${c}"/></svg>`;
  }
  function explainSheet() {
    const e = M.explain(st.asset, selIdx, st.tf);
    let sig = "";
    if (st.tf === "D") for (const k of ["sig_ma", "sig_spec"]) if (st.ind.includes(k)) {
      sig += `<li>${k === "sig_ma" ? "Cruce de medias 20/50" : "Interferencia espectral"}: <b>${signals(k)[selIdx] ? "estaría comprado" : "estaría fuera"}</b> al cierre.</li>`;
    }
    const unit = st.tf === "W" ? "Semana del" : st.tf === "M" ? "Mes desde el" : "Vela del";
    sheet(`${M.ticker(st.asset)} · ${unit} ${e.date}`, `<div class="explain-head">${miniCandle(e)}<div><span class="tag ${e.bullish ? "up" : "down"}">${e.shape.name}</span>
        <p class="small" style="margin:6px 0 0">${e.shape.text}</p></div></div>
      <ul class="clean small">${e.facts.map((f) => `<li>${f}</li>`).join("")}</ul>
      ${e.context.length || sig ? `<div class="sheet-section">Contexto</div><ul class="clean small">${e.context.map((f) => `<li>${f}</li>`).join("")}${sig}</ul>` : ""}
      <p class="small muted">${e.caveat}</p>
      <button class="secondary" data-go-learn>Aprender a leer velas ›</button>`, (body, close) => {
      body.querySelector("[data-go-learn]").addEventListener("click", () => { close(); setTimeout(() => window.QL.go("learn"), 0); });
    });
  }

  // ------------------------------------------------------------ hojas
  function symbolSheet() {
    const rows = (filter) => M.assets.filter((a) => (M.ticker(a) + M.name(a)).toLowerCase().includes(filter.toLowerCase())).map((a) => {
      const q = M.quote(a);
      return `<button class="opt-row" data-a="${a}">${coin(a)}<span class="grow"><b class="ink">${M.ticker(a)}</b><span class="sub">${M.name(a)} / Dólar · Cripto</span></span>
        <span style="text-align:right;font-variant-numeric:tabular-nums"><span class="ink">${M.fmtPx(q.last)}</span><span class="sub ${q.pct >= 0 ? "up" : "down"}">${M.fmtPct(q.pct, 2)}</span></span></button>`;
    }).join("");
    sheet("Buscar símbolo", `<input class="search" type="search" placeholder="Buscar (BTC, Ethereum…)" aria-label="Buscar símbolo"><div data-list>${rows("")}</div>`, (body, close) => {
      const list = body.querySelector("[data-list]");
      body.querySelector("input").addEventListener("input", (e) => { list.innerHTML = rows(e.target.value); });
      list.addEventListener("click", (e) => { const b = e.target.closest("[data-a]"); if (!b) return; st.asset = b.dataset.a; close(); draw(); });
    });
  }
  function typeSheet() {
    sheet("Tipo de gráfico", TYPES.map(([id, name, icon]) => `<button class="opt-row" data-t="${id}"><span style="width:24px;height:24px;display:inline-block">${icon}</span><span class="grow">${name}${id === "ha" ? '<span class="sub">Velas suavizadas: solo para visualizar, no son precios reales</span>' : ""}</span>${st.type === id ? '<span class="check">✓</span>' : ""}</button>`).join(""),
      (body, close) => body.addEventListener("click", (e) => { const b = e.target.closest("[data-t]"); if (!b) return; st.type = b.dataset.t; close(); draw(); }));
  }
  function indSheet() {
    const row = (x) => `<div><button class="opt-row" data-i="${x.id}"><span class="grow">${x.name}</span><span class="info-btn" data-help="${x.id}" role="button" aria-label="Qué es">?</span><span class="switch ${st.ind.includes(x.id) ? "on" : ""}"></span></button>
      <div class="ind-help" data-h="${x.id}" hidden>${x.help}</div></div>`;
    sheet("Indicadores", `<div class="sheet-section">Indicadores técnicos</div>${INDICATORS.map(row).join("")}
      <div class="sheet-section">Estrategias de quantlab (solo en 1D)</div>${STRATS.map(row).join("")}
      <p class="small muted">Los indicadores describen el pasado. Ninguno garantiza qué hará el precio.</p>`, (body) => {
      body.addEventListener("click", (e) => {
        const h = e.target.closest("[data-help]");
        if (h) { e.stopPropagation(); const el = body.querySelector(`[data-h="${h.dataset.help}"]`); el.hidden = !el.hidden; return; }
        const b = e.target.closest("[data-i]"); if (!b) return;
        const id = b.dataset.i;
        st.ind = st.ind.includes(id) ? st.ind.filter((x) => x !== id) : st.ind.concat(id);
        b.querySelector(".switch").classList.toggle("on", st.ind.includes(id));
        draw();
      });
    });
  }

  // ------------------------------------------------------------ eventos
  renderers.chart = function () {
    $("#c-sym").addEventListener("click", symbolSheet);
    $("#c-pill").addEventListener("click", explainSheet);
    $("#c-tools").addEventListener("click", (e) => {
      const b = e.target.closest("button"); if (!b) return;
      if (b.dataset.tf) { st.tf = b.dataset.tf; draw(); }
      else if (b.id === "t-type") typeSheet();
      else if (b.id === "t-ind") indSheet();
      else if (b.id === "t-draw") {
        drawing = !drawing;
        tv.onDrawTap(drawing ? (price) => { (st.draw[st.asset] = st.draw[st.asset] || []).push(price); save(); } : null);
        renderHead();
        const hint = $("#c-chart .draw-hint");
        if (drawing && !hint) $("#c-chart").insertAdjacentHTML("beforeend", '<div class="draw-hint">Toca el gráfico para trazar una línea horizontal</div>');
        if (!drawing && hint) hint.remove();
      } else if (b.id === "t-clear") { st.draw[st.asset] = []; draw(); }
    });
    $("#c-range").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) { st.range = b.dataset.r; draw(); } });
    draw();
  };
  // Al volver a la pestaña, ajustar el tamaño (la barra superior se oculta en esta vista)
  window.QL.onChartShown = () => { if (tv) setTimeout(() => tv.resize(), 0); };
  window.QL.openChart = (asset) => { st.asset = asset; save(); if (tv) draw(); window.QL.go("chart"); };
})();
