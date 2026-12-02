/*
 * Gráfico de velas al estilo terminal de trading, sobre TradingView Lightweight Charts™ (Apache 2.0).
 * API: TV.create(container, M, opts) -> { load(spec), select(i), onSelect(cb), destroy() }
 * spec: { asset, tf: "D"|"W", end (índice de la última vela visible: oculta el futuro),
 *         from, to (fechas del rango visible), overlays: ["sma20","sma50","ema20","vol","rsi"],
 *         markers: [{date, text, position, color, shape}], priceLines: [{price, title, color}] }
 */
(function (root) {
  "use strict";
  const LC = root.LightweightCharts;
  const css = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  // Medias móviles: "sma20", "sma50", "ema20", "sma10"... Colores fijos por nombre para que
  // la misma media tenga siempre el mismo color; el resto toma colores por orden.
  const FIXED = { sma20: "--ov1", sma50: "--ov2", ema20: "--ov3" };
  const isMA = (o) => /^(sma|ema)\d+$/.test(o);
  function maInfo(o, k) {
    const [, kind, p] = o.match(/^(sma|ema)(\d+)$/);
    return { label: `${kind.toUpperCase()} ${p}`, color: FIXED[o] || ["--ov1", "--ov2", "--ov3"][k % 3] };
  }

  function create(container, M, opts = {}) {
    container.innerHTML = "";
    const wrap = document.createElement("div");
    wrap.className = "tv";
    const legend = document.createElement("div");
    legend.className = "tv-legend";
    const host = document.createElement("div");
    host.className = "tv-host";
    host.style.height = (opts.height || 320) + "px";
    wrap.appendChild(host);
    wrap.appendChild(legend);
    container.appendChild(wrap);

    const col = {
      bg: css("--chart-bg"), text: css("--muted"), grid: css("--grid"), line: css("--line"),
      up: css("--up"), down: css("--down"), upVol: css("--up-vol"), downVol: css("--down-vol"),
    };
    // Tamaño explícito (no autoSize): el rango visible se fija en cuanto se cargan los datos,
    // y con autoSize el ancho se mide después, lo que desplazaba las velas.
    const H = opts.height || 320;
    const width = () => Math.max(260, Math.floor(host.getBoundingClientRect().width || container.clientWidth || window.innerWidth - 24));
    const chart = LC.createChart(host, {
      width: width(), height: H,
      layout: { background: { type: "solid", color: col.bg }, textColor: col.text, fontSize: 11,
                fontFamily: "system-ui, -apple-system, Roboto, sans-serif", attributionLogo: true,
                panes: { separatorColor: col.line, separatorHoverColor: col.line } },
      grid: { vertLines: { color: col.grid }, horzLines: { color: col.grid } },
      crosshair: { mode: LC.CrosshairMode.Normal },
      rightPriceScale: { borderColor: col.line },
      timeScale: { borderColor: col.line, rightOffset: 3, minBarSpacing: 0.4 },
      localization: { locale: "es-PE", priceFormatter: (p) => M.fmtPx(p) },
      handleScale: { axisPressedMouseMove: { time: true, price: false } },
    });
    const candles = chart.addSeries(LC.CandlestickSeries, {
      upColor: col.up, downColor: col.down, wickUpColor: col.up, wickDownColor: col.down, borderVisible: false,
      priceLineVisible: true, lastValueVisible: true,
    });
    const markersApi = LC.createSeriesMarkers(candles, []);
    let extra = [], priceLines = [], spec = null, s = null, selectCb = null, selected = null;

    function legendHtml(i) {
      if (!s || i == null || i < 0) return "";
      const up = s.c[i] >= s.o[i], cls = up ? "up" : "down";
      const chg = i > 0 ? s.c[i] / s.c[i - 1] - 1 : 0;
      const f = M.fmtPx;
      let html = `<div class="tv-sym"><b>${spec.asset.replace("-USD", "")}/USD</b> · ${spec.tf === "W" ? "1S" : "1D"} · <span class="muted">${s.dates[i]}</span></div>
        <div class="tv-ohlc">A <span class="${cls}">${f(s.o[i])}</span> Mx <span class="${cls}">${f(s.h[i])}</span>
        Mn <span class="${cls}">${f(s.l[i])}</span> C <span class="${cls}">${f(s.c[i])}</span>
        <span class="${chg >= 0 ? "up" : "down"}">${M.fmtPct(chg, 2)}</span></div>`;
      const ind = (spec.overlays || []).filter(isMA).map((o, k) => {
        const v = s.ind(o)[i], info = maInfo(o, k);
        return `<span style="color:${css(info.color)}">${info.label} ${Number.isFinite(v) ? f(v) : "—"}</span>`;
      });
      if ((spec.overlays || []).includes("rsi")) { const v = s.ind("rsi14")[i]; ind.push(`<span style="color:${css("--ov3")}">RSI ${Number.isFinite(v) ? v.toFixed(1) : "—"}</span>`); }
      if (ind.length) html += `<div class="tv-ind">${ind.join(" ")}</div>`;
      return html;
    }

    function load(newSpec) {
      spec = Object.assign({ tf: "D", overlays: [], markers: [], priceLines: [] }, newSpec);
      s = M.series(spec.asset, spec.tf);
      const end = spec.end == null ? s.n - 1 : Math.min(spec.end, s.n - 1);
      for (const x of extra) chart.removeSeries(x);
      extra = [];
      for (const pl of priceLines) candles.removePriceLine(pl);
      priceLines = [];

      const bars = new Array(end + 1);
      for (let i = 0; i <= end; i++) bars[i] = { time: s.dates[i], open: s.o[i], high: s.h[i], low: s.l[i], close: s.c[i] };
      candles.setData(bars);

      for (const [k, o] of spec.overlays.filter(isMA).entries()) {
        {
          const v = s.ind(o), ser = chart.addSeries(LC.LineSeries, { color: css(maInfo(o, k).color), lineWidth: 2, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
          const d = []; for (let i = 0; i <= end; i++) if (Number.isFinite(v[i])) d.push({ time: s.dates[i], value: v[i] });
          ser.setData(d); extra.push(ser);
        }
      }
      if (spec.overlays.includes("vol")) {
        const vol = chart.addSeries(LC.HistogramSeries, { priceScaleId: "vol", priceFormat: { type: "volume" }, priceLineVisible: false, lastValueVisible: false });
        chart.priceScale("vol").applyOptions({ scaleMargins: { top: 0.8, bottom: 0 } });
        const d = []; for (let i = 0; i <= end; i++) d.push({ time: s.dates[i], value: s.v[i], color: s.c[i] >= s.o[i] ? col.upVol : col.downVol });
        vol.setData(d); extra.push(vol);
      }
      if (spec.overlays.includes("rsi")) {
        const r = s.ind("rsi14");
        const ser = chart.addSeries(LC.LineSeries, { color: css("--ov3"), lineWidth: 2, priceLineVisible: false, lastValueVisible: true }, 1);
        const d = []; for (let i = 0; i <= end; i++) if (Number.isFinite(r[i])) d.push({ time: s.dates[i], value: r[i] });
        ser.setData(d);
        for (const lvl of [70, 30]) ser.createPriceLine({ price: lvl, color: col.text, lineWidth: 1, lineStyle: LC.LineStyle.Dashed, axisLabelVisible: true, title: "" });
        extra.push(ser);
        const panes = chart.panes();
        if (panes[1]) panes[1].setHeight(Math.round((opts.height || 320) * 0.26));
      }
      for (const p of spec.priceLines) {
        priceLines.push(candles.createPriceLine({ price: p.price, color: p.color || css("--accent"), lineWidth: 1, lineStyle: LC.LineStyle.Dashed, axisLabelVisible: true, title: p.title || "" }));
      }
      const mk = (spec.markers || []).filter((m) => s.pos.has(m.date) && s.pos.get(m.date) <= end).map((m) => ({
        time: m.date, position: m.position || "aboveBar", shape: m.shape || (m.position === "belowBar" ? "arrowUp" : "arrowDown"),
        color: m.color || css("--accent"), text: m.text || "",
      })).sort((a, b) => (a.time < b.time ? -1 : 1));
      markersApi.setMarkers(mk);

      // Margen arriba para la leyenda y abajo para el volumen
      candles.priceScale().applyOptions({ scaleMargins: { top: 0.16, bottom: spec.overlays.includes("vol") ? 0.22 : 0.06 } });
      let last = end;
      if (spec.from || spec.to) {
        const a = s.indexOf(spec.from || s.dates[0]), b = spec.to ? Math.min(s.indexOf(spec.to), end) : end;
        chart.timeScale().setVisibleLogicalRange({ from: a - 0.5, to: b + 2.5 });
        last = b;
      } else {
        const bars0 = spec.bars || 120;
        chart.timeScale().setVisibleLogicalRange({ from: end - bars0, to: end + 3 });
      }
      selected = last;
      legend.innerHTML = legendHtml(last);
    }

    let lastW = width();
    const onResize = () => { const w = width(); if (w !== lastW && host.isConnected) { lastW = w; chart.resize(w, H); } };
    window.addEventListener("resize", onResize);

    chart.subscribeCrosshairMove((p) => {
      if (!s) return;
      const i = p && p.time ? s.pos.get(typeof p.time === "string" ? p.time : toIso(p.time)) : selected;
      legend.innerHTML = legendHtml(i == null ? selected : i);
    });
    chart.subscribeClick((p) => {
      if (!s || !p || !p.time) return;
      const i = s.pos.get(typeof p.time === "string" ? p.time : toIso(p.time));
      if (i == null) return;
      selected = i;
      legend.innerHTML = legendHtml(i);
      if (selectCb) selectCb(i, s);
    });
    function toIso(t) { return typeof t === "object" ? `${t.year}-${String(t.month).padStart(2, "0")}-${String(t.day).padStart(2, "0")}` : new Date(t * 1000).toISOString().slice(0, 10); }

    return {
      chart, load,
      onSelect(cb) { selectCb = cb; },
      series: () => s,
      fit() { chart.timeScale().fitContent(); },
      destroy() { window.removeEventListener("resize", onResize); chart.remove(); container.innerHTML = ""; },
    };
  }

  root.TV = { create };
})(window);
