/* Pestaña Práctica: "replay" de velas reales con el futuro oculto. Simulado: no hay dinero real. */
(function () {
  "use strict";
  const { Q, M, $, store, usd, pct, table, css, renderers } = window.QL;
  const root = () => $("#practice-root");
  const CAPITAL = 10000;
  const IND = [["sma20", "SMA 20"], ["sma50", "SMA 50"], ["vol", "Volumen"], ["rsi", "RSI"]];
  let cfg = Object.assign({ asset: "BTC-USD", dur: 60, year: "any", stop: 0, ind: ["sma20", "sma50", "vol"] }, store.get("ql_replay_cfg", {}));
  let G = null, tv = null;

  const rateOf = (asset) => { const cm = Q.COST_PRESETS.global_exchange_taker; return (cm.commission_bps + (cm.asset_half_spread_bps[asset] ?? cm.half_spread_bps)) / 1e4; };

  // ------------------------------------------------------------ configuración
  function renderSetup() {
    const hist = store.get("ql_replay_hist", []);
    const wins = hist.filter((h) => h.you > h.bh).length;
    const s = M.series(cfg.asset);
    const years = []; for (let y = +s.dates[200].slice(0, 4); y <= +s.dates[s.n - 61].slice(0, 4); y++) years.push(y);
    root().innerHTML = `<h2>Práctica con velas reales</h2>
      <p class="small muted">Te llevamos a una fecha del pasado y <b>ocultamos el futuro</b>. Decide en cada cierre si compras, vendes o esperas, y avanza vela a vela.
        Al final te comparamos con comprar y mantener. Capital simulado: USD 10.000; costos de un exchange internacional (supuesto).</p>
      <div class="card">
        <div class="grid2">
          <label class="field">Activo<select id="r-asset">${M.assets.map((a) => `<option value="${a}">${M.ticker(a)} · ${M.name(a)}</option>`).join("")}</select></label>
          <label class="field">Duración<select id="r-dur"><option value="60">60 velas (2 meses)</option><option value="120">120 velas (4 meses)</option><option value="250">250 velas (8 meses)</option></select></label>
          <label class="field">Año de inicio<select id="r-year"><option value="any">Al azar</option>${years.map((y) => `<option>${y}</option>`).join("")}</select></label>
          <label class="field">Stop automático<select id="r-stop"><option value="0">Sin stop</option><option value="0.05">5 % bajo la entrada</option><option value="0.1">10 % bajo la entrada</option></select></label>
        </div>
        <div class="small muted" style="margin:10px 0 4px">Indicadores</div>
        <div class="chips" id="r-ind">${IND.map(([id, l]) => `<button class="chip ${cfg.ind.includes(id) ? "on" : ""}" data-id="${id}">${l}</button>`).join("")}</div>
        <button class="primary" id="r-go">Empezar</button>
      </div>
      ${hist.length ? `<div class="card"><h3 style="margin-top:0">Tu historial</h3>
        <p class="small">Superaste a comprar y mantener en <b class="ink">${wins} de ${hist.length}</b> sesiones. Resultado medio: tú ${pct(hist.reduce((a, h) => a + h.you, 0) / hist.length)}, comprar y mantener ${pct(hist.reduce((a, h) => a + h.bh, 0) / hist.length)}.</p>
        <p class="small muted">Con pocas sesiones no se puede distinguir habilidad de suerte. Si lo superas de forma consistente en muchas sesiones, en distintos años y después de costos, vale la pena analizar por qué.</p>
        <button class="secondary" id="r-clear">Borrar historial</button></div>` : ""}
      <div class="warn">Práctica con datos históricos: todas las operaciones son simuladas e hipotéticas.</div>`;
    $("#r-asset").value = cfg.asset; $("#r-dur").value = String(cfg.dur); $("#r-year").value = String(cfg.year); $("#r-stop").value = String(cfg.stop);
    $("#r-ind").addEventListener("click", (e) => { const b = e.target.closest(".chip"); if (!b) return; b.classList.toggle("on"); });
    if ($("#r-clear")) $("#r-clear").addEventListener("click", () => { store.set("ql_replay_hist", []); renderSetup(); });
    $("#r-go").addEventListener("click", () => {
      cfg = { asset: $("#r-asset").value, dur: +$("#r-dur").value, year: $("#r-year").value, stop: +$("#r-stop").value,
              ind: Array.from(document.querySelectorAll("#r-ind .chip.on")).map((b) => b.dataset.id) };
      store.set("ql_replay_cfg", cfg);
      startGame();
    });
  }

  // ------------------------------------------------------------ juego
  function startGame() {
    const s = M.series(cfg.asset);
    let lo = 200, hi = s.n - cfg.dur - 1;
    if (cfg.year !== "any") { lo = Math.max(lo, s.indexOf(cfg.year + "-01-01")); hi = Math.min(hi, s.indexOf(cfg.year + "-12-31")); }
    if (hi < lo) hi = lo;
    const s0 = lo + Math.floor(Math.random() * (hi - lo + 1));
    G = { s, s0, end: s0 + cfg.dur, cur: s0, cash: CAPITAL, units: 0, entry: null, stopPx: null, trades: [], costs: 0, eq: [CAPITAL], rate: rateOf(cfg.asset) };
    root().innerHTML = `<div style="display:flex;align-items:center;justify-content:space-between;padding:8px 0"><span style="display:flex;align-items:center;gap:8px">${window.QL.coin(cfg.asset)}<b class="ink">${M.ticker(cfg.asset)} · 1D</b><span class="tag hypo">Replay</span></span>
        <button class="back" id="g-quit" style="padding:0">Terminar ›</button></div>
      <div id="r-chart" class="chart-box"></div>
      <div class="status" id="r-status"></div>
      <div class="actions"><button class="btn-buy" id="a-buy">Comprar</button><button class="btn-sell" id="a-sell">Vender</button></div>
      <div class="steps"><button id="s1">Siguiente ›</button><button id="s5">+5 ›››</button><button id="s20">+20 ›››</button></div>
      <div class="card" id="r-candle"></div>
      <p class="small muted">Comprar/Vender se ejecuta al cierre de la vela actual (la última visible), con comisión y spread. El futuro aparece al avanzar.</p>`;
    tv = window.TV.create($("#r-chart"), M, { height: Math.max(280, Math.min(460, Math.round(window.innerHeight * 0.45))) });
    $("#a-buy").addEventListener("click", buy);
    $("#a-sell").addEventListener("click", () => sell(G.s.c[G.cur], "Venta"));
    $("#s1").addEventListener("click", () => step(1));
    $("#s5").addEventListener("click", () => step(5));
    $("#s20").addEventListener("click", () => step(20));
    $("#g-quit").addEventListener("click", finish);
    update();
  }

  const equity = () => G.cash + G.units * G.s.c[G.cur];
  const bhEquity = (i) => (CAPITAL * (1 - G.rate)) / G.s.c[G.s0] * G.s.c[i];

  function buy() {
    if (G.units > 0) return;
    const px = G.s.c[G.cur], fee = G.cash * G.rate;
    G.units = (G.cash - fee) / px; G.costs += fee; G.cash = 0; G.entry = px;
    G.stopPx = cfg.stop ? px * (1 - cfg.stop) : null;
    G.trades.push({ i: G.cur, side: "Compra", px, amount: G.units * px });
    update();
  }
  function sell(px, why) {
    if (G.units <= 0) return;
    const gross = G.units * px, fee = gross * G.rate;
    G.costs += fee; G.cash = gross - fee;
    G.trades.push({ i: G.cur, side: why, px, amount: gross, pnl: px / G.entry - 1 });
    G.units = 0; G.entry = null; G.stopPx = null;
    update();
  }
  function step(k) {
    for (let j = 0; j < k && G.cur < G.end; j++) {
      G.cur++;
      // Stop: si el mínimo de la nueva vela lo toca, se vende al stop (o a la apertura si abrió por debajo)
      if (G.units > 0 && G.stopPx && G.s.l[G.cur] <= G.stopPx) sell(Math.min(G.s.o[G.cur], G.stopPx), "Stop");
      G.eq.push(equity());
    }
    if (G.cur >= G.end) finish(); else update();
  }

  function markers() {
    return G.trades.map((t) => ({ date: G.s.dates[t.i], position: t.side === "Compra" ? "belowBar" : "aboveBar",
      shape: t.side === "Compra" ? "arrowUp" : "arrowDown", color: t.side === "Compra" ? css("--up") : css("--down"),
      text: t.side === "Compra" ? "C" : t.side === "Stop" ? "Stop" : "V" }));
  }

  function update() {
    const s = G.s, i = G.cur;
    tv.load({ asset: cfg.asset, tf: "D", end: i, bars: 110, overlays: cfg.ind, markers: markers(),
              priceLines: [G.entry ? { price: G.entry, title: "Entrada", color: css("--accent") } : null, G.stopPx ? { price: G.stopPx, title: "Stop", color: css("--down") } : null].filter(Boolean) });
    const you = equity() / CAPITAL - 1, bh = bhEquity(i) / CAPITAL - 1;
    $("#r-status").innerHTML = `<div class="kpi"><div class="k">Fecha</div><div class="v">${s.dates[i].slice(2)}</div><div class="d">quedan ${G.end - i} velas</div></div>
      <div class="kpi"><div class="k">Tu capital</div><div class="v ${you >= 0 ? "pos" : "neg"}">${pct(you)}</div><div class="d">${usd(equity())}</div></div>
      <div class="kpi"><div class="k">Comprar y mantener</div><div class="v ${bh >= 0 ? "pos" : "neg"}">${pct(bh)}</div><div class="d">${G.units > 0 ? `Comprado ${pct(s.c[i] / G.entry - 1)}` : "Estás fuera"}</div></div>`;
    $("#a-buy").disabled = G.units > 0;
    $("#a-sell").disabled = G.units <= 0;
    const e = M.explain(cfg.asset, i);
    $("#r-candle").innerHTML = `<div class="small"><span class="tag ${e.bullish ? "up" : "down"}">${e.shape.name}</span> ${e.facts[2] || ""}</div>
      <details><summary class="small">Explicar esta vela</summary><ul class="clean small">${e.facts.concat(e.context).map((f) => `<li>${f}</li>`).join("")}</ul></details>`;
  }

  function finish() {
    if (G.units > 0) sell(G.s.c[G.cur], "Cierre final");
    const s = G.s, you = equity() / CAPITAL - 1, bh = bhEquity(G.cur) / CAPITAL - 1;
    const mdd = Math.min(...Q.drawdown(G.eq));
    let held = 0; { let pos = false, k = 0; for (let i = G.s0; i <= G.cur; i++) { while (k < G.trades.length && G.trades[k].i === i) { pos = G.trades[k].side === "Compra"; k++; } if (pos) held++; } }
    const hist = store.get("ql_replay_hist", []);
    hist.push({ asset: cfg.asset, start: s.dates[G.s0], end: s.dates[G.cur], you, bh, trades: G.trades.length });
    store.set("ql_replay_hist", hist.slice(-200));
    const wins = hist.filter((h) => h.you > h.bh).length;
    root().innerHTML = `<h2>Resultado <span class="tag hypo">Simulado</span></h2>
      <p class="small muted">${M.ticker(cfg.asset)} del ${s.dates[G.s0]} al ${s.dates[G.cur]} (${G.cur - G.s0} velas).</p>
      <div class="kpis">
        <div class="kpi"><div class="k">Tu resultado</div><div class="v ${you >= 0 ? "pos" : "neg"}">${pct(you)}</div><div class="d">${usd(CAPITAL * (1 + you))}</div></div>
        <div class="kpi"><div class="k">Comprar y mantener</div><div class="v ${bh >= 0 ? "pos" : "neg"}">${pct(bh)}</div><div class="d">${usd(CAPITAL * (1 + bh))}</div></div>
        <div class="kpi"><div class="k">Tu peor caída</div><div class="v neg">${pct(mdd)}</div><div class="d">desde un máximo de tu capital</div></div>
        <div class="kpi"><div class="k">Operaciones y costos</div><div class="v">${G.trades.length}</div><div class="d">costos ${usd(G.costs)} · invertido ${pct(held / (G.cur - G.s0 + 1), 0)} del tiempo</div></div>
      </div>
      <div class="feedback ${you > bh ? "ok" : "no"}">${you > bh ? `Esta vez superaste a comprar y mantener por ${pct(you - bh)}.` : `Esta vez comprar y mantener rindió ${pct(bh - you)} más.`}
        Llevas <b>${wins} de ${hist.length}</b> sesiones por encima. Una sola sesión no demuestra habilidad: repite muchas veces y en años distintos.</div>
      <div id="r-final" class="chart-box"></div>
      <p class="small muted">Tus operaciones sobre las velas del período (C = compra, V = venta).</p>
      ${G.trades.length ? `<div class="card"><h3 style="margin-top:0">Tus operaciones</h3>${table(["Fecha", "Acción", "Precio", "Resultado"],
        G.trades.map((t) => [s.dates[t.i], t.side === "Compra" ? '<span class="up">Compra</span>' : `<span class="down">${t.side}</span>`, M.fmtPx(t.px), t.pnl != null ? `<span class="${t.pnl >= 0 ? "pos" : "neg"}">${pct(t.pnl)}</span>` : "—"]))}</div>` : ""}
      <button class="primary" id="r-again">Jugar otra vez</button><button class="secondary" id="r-setup">Cambiar configuración</button>`;
    const fin = window.TV.create($("#r-final"), M, { height: 280 });
    fin.load({ asset: cfg.asset, tf: "D", end: G.cur, from: s.dates[Math.max(0, G.s0 - 20)], to: s.dates[G.cur], overlays: cfg.ind.filter((x) => x !== "rsi"), markers: markers() });
    $("#r-again").addEventListener("click", startGame);
    $("#r-setup").addEventListener("click", renderSetup);
    window.scrollTo(0, 0);
  }

  renderers.practice = renderSetup;
})();
