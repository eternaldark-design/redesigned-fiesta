/* Gráficos SVG mínimos, sin dependencias: líneas con tooltip táctil (crosshair). */
(function (root) {
  "use strict";
  const NS = "http://www.w3.org/2000/svg";

  function el(tag, attrs, parent) {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }
  function cssVar(name) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim(); }

  function niceTicks(lo, hi, n) {
    const span = hi - lo || 1;
    const step0 = span / n, mag = Math.pow(10, Math.floor(Math.log10(step0)));
    const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => span / s <= n) || 10 * mag;
    const out = [];
    for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) out.push(v);
    return out;
  }
  function logTicks(lo, hi) {
    const out = [];
    for (let e = Math.floor(Math.log10(lo)); e <= Math.ceil(Math.log10(hi)); e++)
      for (const m of [1, 2, 5]) { const v = m * Math.pow(10, e); if (v >= lo && v <= hi) out.push(v); }
    return out.length >= 2 ? out : niceTicks(lo, hi, 4);
  }

  /**
   * opts: { title, dates: [str], series: [{name, values, color, dash}], log, yFmt, height, zeroLine }
   */
  function lineChart(container, opts) {
    container.innerHTML = "";
    const wrap = document.createElement("div");
    wrap.className = "chart";
    if (opts.title) { const t = document.createElement("div"); t.className = "title"; t.textContent = opts.title; wrap.appendChild(t); }
    if (opts.series.length > 1) {
      const lg = document.createElement("div"); lg.className = "legend";
      for (const s of opts.series) {
        const sp = document.createElement("span");
        const i = document.createElement("i");
        i.style.borderTopColor = s.color; if (s.dash === "dash") i.className = "dash"; if (s.dash === "dot") i.className = "dot";
        sp.appendChild(i); sp.appendChild(document.createTextNode(s.name)); lg.appendChild(sp);
      }
      wrap.appendChild(lg);
    }
    container.appendChild(wrap);
    const W = Math.max(280, wrap.clientWidth || 340), H = opts.height || 220;
    const m = { l: 52, r: 10, t: 8, b: 26 };
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": opts.title || "gráfico" }, wrap);
    const n = opts.dates.length;
    let lo = Infinity, hi = -Infinity;
    for (const s of opts.series) for (const v of s.values) if (Number.isFinite(v) && (!opts.log || v > 0)) { lo = Math.min(lo, v); hi = Math.max(hi, v); }
    if (opts.zeroLine) { lo = Math.min(lo, 0); hi = Math.max(hi, 0); }
    if (lo === hi) { lo -= 1; hi += 1; }
    const tf = opts.log ? Math.log : (v) => v;
    const pad = (tf(hi) - tf(lo)) * 0.05;
    const y0 = tf(lo) - pad, y1 = tf(hi) + pad;
    const X = (i) => m.l + (i / Math.max(1, n - 1)) * (W - m.l - m.r);
    const Y = (v) => m.t + (1 - (tf(v) - y0) / (y1 - y0)) * (H - m.t - m.b);
    const grid = cssVar("--grid"), muted = cssVar("--muted");
    const ticks = opts.log ? logTicks(lo, hi) : niceTicks(lo, hi, 4);
    const fmt = opts.yFmt || ((v) => v.toLocaleString("es-PE", { maximumFractionDigits: 0 }));
    for (const v of ticks) {
      const y = Y(v);
      if (y < m.t - 1 || y > H - m.b + 1) continue;
      el("line", { x1: m.l, x2: W - m.r, y1: y, y2: y, stroke: grid, "stroke-width": 1 }, svg);
      const tx = el("text", { x: m.l - 6, y: y + 4, "text-anchor": "end", "font-size": 10.5, fill: muted }, svg);
      tx.textContent = fmt(v);
    }
    if (opts.zeroLine) el("line", { x1: m.l, x2: W - m.r, y1: Y(0), y2: Y(0), stroke: muted, "stroke-width": 1 }, svg);
    // Eje X: años
    // Rangos largos: un rótulo por año. Rangos cortos (< ~2 años): uno por trimestre.
    const days = (Date.parse(opts.dates[n - 1]) - Date.parse(opts.dates[0])) / 864e5;
    const short = days < 700;
    const MES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
    const keyOf = (d) => (short ? d.slice(0, 4) + "-" + Math.floor((+d.slice(5, 7) - 1) / 3) : d.slice(0, 4));
    let lastKey = keyOf(opts.dates[0]);
    const minGap = short ? 44 : 34;
    let lastX = -Infinity;
    for (let i = 1; i < n; i++) {
      const key = keyOf(opts.dates[i]);
      if (key === lastKey) continue;
      lastKey = key;
      const x = X(i);
      if (x - lastX < minGap || x > W - m.r - 14) continue;
      lastX = x;
      const d = opts.dates[i];
      const tx = el("text", { x, y: H - 8, "text-anchor": "middle", "font-size": 10.5, fill: muted }, svg);
      tx.textContent = short ? MES[+d.slice(5, 7) - 1] + " " + d.slice(2, 4) : d.slice(0, 4);
    }
    // Líneas (submuestreo para el ancho de pantalla)
    const step = Math.max(1, Math.floor(n / (W * 1.5)));
    for (const s of opts.series) {
      let d = "", pen = false;
      for (let i = 0; i < n; i += step) {
        const v = s.values[i];
        if (!Number.isFinite(v) || (opts.log && v <= 0)) { pen = false; continue; }
        d += (pen ? "L" : "M") + X(i).toFixed(1) + " " + Y(v).toFixed(1);
        pen = true;
      }
      const last = n - 1;
      if ((last % step) && Number.isFinite(s.values[last])) d += "L" + X(last).toFixed(1) + " " + Y(s.values[last]).toFixed(1);
      el("path", { d, fill: "none", stroke: s.color, "stroke-width": s.dash ? 1.6 : 2, "stroke-linejoin": "round",
                   "stroke-dasharray": s.dash === "dash" ? "6 4" : s.dash === "dot" ? "2 3" : "" }, svg);
    }
    // Tooltip
    const cross = el("line", { y1: m.t, y2: H - m.b, stroke: muted, "stroke-width": 1, visibility: "hidden" }, svg);
    const tip = document.createElement("div"); tip.className = "tip"; wrap.appendChild(tip);
    const valFmt = opts.tipFmt || fmt;
    function show(clientX) {
      const r = svg.getBoundingClientRect();
      const sx = ((clientX - r.left) / r.width) * W;
      const i = Math.round(((sx - m.l) / (W - m.l - m.r)) * (n - 1));
      if (i < 0 || i >= n) return hide();
      cross.setAttribute("x1", X(i)); cross.setAttribute("x2", X(i)); cross.setAttribute("visibility", "visible");
      tip.innerHTML = `<b>${opts.dates[i]}</b>` + opts.series.map((s) =>
        `<div class="row"><span style="color:${s.color}">●</span><span style="flex:1">${s.name}</span><span>${Number.isFinite(s.values[i]) ? valFmt(s.values[i]) : "—"}</span></div>`).join("");
      tip.style.display = "block";
      const px = (X(i) / W) * r.width;
      const left = px > r.width / 2 ? px - tip.offsetWidth - 10 : px + 10;
      tip.style.left = Math.max(0, left) + "px";
      tip.style.top = (wrap.querySelector(".legend") ? 40 : 24) + "px";
    }
    function hide() { cross.setAttribute("visibility", "hidden"); tip.style.display = "none"; }
    svg.addEventListener("pointermove", (e) => show(e.clientX));
    svg.addEventListener("pointerdown", (e) => show(e.clientX));
    svg.addEventListener("pointerleave", hide);
    svg.addEventListener("touchmove", (e) => { if (e.touches[0]) show(e.touches[0].clientX); }, { passive: true });
    return wrap;
  }

  root.QCharts = { lineChart, cssVar };
})(window);
