/* Pestaña Gráfico: velas con indicadores y explicación de la vela seleccionada. */
(function () {
  "use strict";
  const { Q, M, R, $, store, css, renderers } = window.QL;

  const IND = [
    { id: "sma20", label: "SMA 20", color: "--ov1" },
    { id: "sma50", label: "SMA 50", color: "--ov2" },
    { id: "ema20", label: "EMA 20", color: "--ov3" },
    { id: "vol", label: "Volumen" },
    { id: "rsi", label: "RSI 14" },
    { id: "sig_ma", label: "Señales cruce 20/50" },
    { id: "sig_spec", label: "Señales espectral" },
  ];
  const RANGES = [["3M", 90], ["6M", 180], ["1A", 365], ["3A", 1095], ["Todo", Infinity]];
  const SPEC = R.phase1.spectral_best_params;
  let state = Object.assign({ asset: "BTC-USD", tf: "D", ind: ["sma20", "sma50", "vol"], range: "6M" }, store.get("ql_chart", {}));
  let tv = null;

  function signals(asset, kind) {
    const c = M.series(asset, "D").c;
    return kind === "sig_ma" ? Q.maCross(c, { fast: 20, slow: 50 })
      : Q.spectral(c, { periods: SPEC.periods, memory: SPEC.memory, entry_threshold: SPEC.entry_threshold, trend_filter: SPEC.trend_filter });
  }

  function markers() {
    if (state.tf !== "D") return [];
    const s = M.series(state.asset, "D"), out = [];
    for (const kind of ["sig_ma", "sig_spec"]) {
      if (!state.ind.includes(kind)) continue;
      const sig = signals(state.asset, kind), tag = kind === "sig_ma" ? "MA" : "ψ";
      for (let t = 1; t < sig.length; t++) {
        if (sig[t] === 1 && sig[t - 1] === 0) out.push({ date: s.dates[t], position: "belowBar", shape: "arrowUp", color: css("--up"), text: tag + " C" });
        if (sig[t] === 0 && sig[t - 1] === 1) out.push({ date: s.dates[t], position: "aboveBar", shape: "arrowDown", color: css("--down"), text: tag + " V" });
      }
    }
    return out;
  }

  function miniCandle(e) {
    const H = 54, pad = 3, lo = e.l, hi = e.h, span = hi - lo || 1;
    const y = (v) => pad + (1 - (v - lo) / span) * (H - 2 * pad);
    const col = e.bullish ? css("--up") : css("--down");
    const top = y(Math.max(e.o, e.c)), bot = y(Math.min(e.o, e.c));
    return `<svg class="mini-candle" viewBox="0 0 34 ${H}" aria-hidden="true"><line x1="17" x2="17" y1="${y(hi)}" y2="${y(lo)}" stroke="${col}" stroke-width="2"/>
      <rect x="9" y="${top}" width="16" height="${Math.max(2, bot - top)}" rx="2" fill="${col}"/></svg>`;
  }

  function explain(i) {
    const e = M.explain(state.asset, i, state.tf);
    let sigTxt = "";
    if (state.tf === "D") {
      for (const kind of ["sig_ma", "sig_spec"]) {
        if (!state.ind.includes(kind)) continue;
        const sig = signals(state.asset, kind);
        sigTxt += `<li>${kind === "sig_ma" ? "Cruce de medias 20/50" : "Interferencia espectral"}: <b>${sig[i] ? "estaría comprado" : "estaría fuera"}</b> al cierre de esta vela.</li>`;
      }
    }
    $("#g-explain").innerHTML = `<div class="explain-head">
        <div style="display:flex;gap:10px;align-items:center">${miniCandle(e)}<div><h3>${state.tf === "W" ? "Semana del" : "Vela del"} ${e.date}</h3>
        <span class="tag ${e.bullish ? "up" : "down"}">${e.shape.name}</span></div></div></div>
      <p class="small" style="margin-top:10px">${e.shape.text}</p>
      <ul class="clean small">${e.facts.map((f) => `<li>${f}</li>`).join("")}</ul>
      ${e.context.length ? `<h3>Contexto</h3><ul class="clean small">${e.context.map((f) => `<li>${f}</li>`).join("")}${sigTxt}</ul>` : ""}
      <p class="small muted">${e.caveat} Toca otra vela para que te la explique.</p>`;
  }

  function draw() {
    store.set("ql_chart", state);
    const days = RANGES.find((r) => r[0] === state.range)[1];
    const bars = days === Infinity ? Infinity : Math.round(state.tf === "W" ? days / 7 : days);
    const s = M.series(state.asset, state.tf);
    const h = Math.max(300, Math.min(520, Math.round(window.innerHeight * 0.52)));
    tv = window.TV.create($("#g-chart"), M, { height: h });
    tv.load({ asset: state.asset, tf: state.tf, overlays: state.ind.filter((x) => !x.startsWith("sig_")), markers: markers(),
              bars: bars === Infinity ? s.n : bars });
    tv.onSelect((i) => explain(i));
    explain(s.n - 1);
    document.querySelectorAll("#g-ind .chip").forEach((b) => b.classList.toggle("on", state.ind.includes(b.dataset.id)));
    document.querySelectorAll("#g-tf button").forEach((b) => b.classList.toggle("on", b.dataset.tf === state.tf));
    document.querySelectorAll("#g-range button").forEach((b) => b.classList.toggle("on", b.dataset.r === state.range));
    $("#g-asset").value = state.asset;
  }

  renderers.chart = function () {
    $("#g-ind").innerHTML = IND.map((x) => `<button class="chip" data-id="${x.id}">${x.color ? `<i style="background:${css(x.color)}"></i>` : ""}${x.label}</button>`).join("");
    $("#g-range").innerHTML = RANGES.map(([k]) => `<button data-r="${k}">${k}</button>`).join("");
    $("#g-ind").addEventListener("click", (e) => {
      const b = e.target.closest(".chip"); if (!b) return;
      const id = b.dataset.id;
      state.ind = state.ind.includes(id) ? state.ind.filter((x) => x !== id) : state.ind.concat(id);
      draw();
    });
    $("#g-tf").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) { state.tf = b.dataset.tf; draw(); } });
    $("#g-range").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) { state.range = b.dataset.r; draw(); } });
    $("#g-asset").addEventListener("change", (e) => { state.asset = e.target.value; draw(); });
    draw();
  };
})();
