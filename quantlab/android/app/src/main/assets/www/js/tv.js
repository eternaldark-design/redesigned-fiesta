/*
 * Gráfico financiero sobre TradingView Lightweight Charts™ v5 (Apache 2.0, © TradingView, Inc.).
 *
 * TV.create(container, M, opts) -> { load(spec), onSelect(cb), onDrawTap(cb), destroy(), chart }
 * spec: {
 *   asset, tf: "D"|"W"|"M", type: "candles"|"hollow"|"bars"|"line"|"area"|"ha",
 *   end: índice de la última vela cargada (oculta el futuro), from/to: rango visible, bars: nº de velas visibles,
 *   overlays: ["sma20","sma50","ema20","bb","vol","rsi","macd"], markers: [...], priceLines: [...],
 *   drawings: [precios de líneas horizontales del usuario], watermark: true|false
 * }
 */
(function (root) {
  "use strict";
  const LC = root.LightweightCharts;
  const css = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const FIXED = { sma20: "--ov1", sma50: "--ov2", ema20: "--ov3" };
  const isMA = (o) => /^(sma|ema)\d+$/.test(o);
  function maInfo(o, k) {
    const [, kind, p] = o.match(/^(sma|ema)(\d+)$/);
    return { label: `${kind.toUpperCase()} ${p}`, color: FIXED[o] || ["--ov1", "--ov2", "--ov3"][k % 3] };
  }
  const TF_LABEL = { D: "1D", W: "1S", M: "1M" };
  const fmtVol = (v) => (v >= 1e9 ? (v / 1e9).toFixed(2) + " B" : v >= 1e6 ? (v / 1e6).toFixed(2) + " M" : v >= 1e3 ? (v / 1e3).toFixed(1) + " K" : String(Math.round(v)));

  function create(container, M, opts = {}) {
    container.innerHTML = "";
    const wrap = document.createElement("div");
    wrap.className = "tv";
    const host = document.createElement("div");
    host.className = "tv-host";
    const legend = document.createElement("div");
    legend.className = "tv-legend";
    wrap.appendChild(host);
    wrap.appendChild(legend);
    container.appendChild(wrap);

    const H = () => (typeof opts.height === "function" ? opts.height() : opts.height || 320);
    host.style.height = H() + "px";
    const width = () => Math.max(260, Math.floor(host.getBoundingClientRect().width || container.clientWidth || window.innerWidth));
    const col = {
      bg: css("--chart-bg"), text: css("--muted"), grid: css("--grid"), line: css("--line"), cross: css("--cross"),
      up: css("--up"), down: css("--down"), upVol: css("--up-vol"), downVol: css("--down-vol"), wm: css("--watermark"),
    };
    // Tamaño explícito (no autoSize): el rango visible se fija en cuanto se cargan los datos.
    const chart = LC.createChart(host, {
      width: width(), height: H(),
      layout: { background: { type: "solid", color: col.bg }, textColor: col.text, fontSize: 11,
                fontFamily: "-apple-system, BlinkMacSystemFont, 'Trebuchet MS', Roboto, Ubuntu, sans-serif", attributionLogo: true,
                panes: { separatorColor: col.line, separatorHoverColor: col.line, enableResize: true } },
      grid: { vertLines: { color: col.grid }, horzLines: { color: col.grid } },
      crosshair: { mode: LC.CrosshairMode.Normal,
                   vertLine: { color: col.cross, labelBackgroundColor: css("--surface-3") },
                   horzLine: { color: col.cross, labelBackgroundColor: css("--surface-3") } },
      rightPriceScale: { borderVisible: false },
      timeScale: { borderVisible: false, rightOffset: 5, minBarSpacing: 0.4 },
      localization: { locale: "es-PE", priceFormatter: (p) => M.fmtPx(p) },
      handleScale: { axisPressedMouseMove: { time: true, price: true } },
    });

    let main = null, markersApi = null, watermark = null;
    let extra = [], userLines = [], spec = null, s = null, selectCb = null, drawCb = null, selected = null;
    let paneKinds = ["price"];

    // ---------------------------------------------------------------- leyenda (estilo terminal)
    function legendHtml(i) {
      if (!s || i == null || i < 0) return "";
      const up = s.c[i] >= s.o[i], cls = up ? "up" : "down", f = M.fmtPx;
      const chg = i > 0 ? s.c[i] - s.c[i - 1] : 0, chgP = i > 0 ? s.c[i] / s.c[i - 1] - 1 : 0;
      let html = `<div class="tv-title"><b>${M.name(spec.asset)} / Dólar</b> · ${TF_LABEL[spec.tf]} · <span class="muted">${s.dates[i]}</span></div>
        <div class="tv-ohlc"><span>A<b class="${cls}">${f(s.o[i])}</b></span><span>Máx<b class="${cls}">${f(s.h[i])}</b></span>
        <span>Mín<b class="${cls}">${f(s.l[i])}</b></span><span>C<b class="${cls}">${f(s.c[i])}</b></span>
        <b class="${chg >= 0 ? "up" : "down"}">${chg >= 0 ? "+" : "−"}${f(Math.abs(chg))} (${M.fmtPct(chgP, 2)})</b></div>`;
      const rows = [];
      spec.overlays.filter(isMA).forEach((o, k) => {
        const v = s.ind(o)[i], info = maInfo(o, k);
        rows.push(`<div><span class="tv-ind-name">${info.label} close</span> <b style="color:${css(info.color)}">${Number.isFinite(v) ? f(v) : "∅"}</b></div>`);
      });
      if (spec.overlays.includes("bb")) {
        const u = s.ind("bbu20")[i], m = s.ind("bb20")[i], l = s.ind("bbl20")[i], c = css("--bb");
        rows.push(`<div><span class="tv-ind-name">BB 20 2</span> <b style="color:${c}">${Number.isFinite(m) ? `${f(m)} ${f(u)} ${f(l)}` : "∅"}</b></div>`);
      }
      if (spec.overlays.includes("vol")) rows.push(`<div><span class="tv-ind-name">Vol</span> <b class="${cls}">${fmtVol(s.v[i])}</b></div>`);
      if (rows.length) html += `<div class="tv-ind">${rows.join("")}</div>`;
      return html;
    }
    function paneLegends(i) {
      wrap.querySelectorAll(".tv-pane-legend").forEach((x) => x.remove());
      if (!s || i == null) return;
      let top = 0;
      chart.panes().forEach((p, k) => {
        const h = p.getHeight();
        if (k > 0) {
          let txt = "";
          if (paneKinds[k] === "rsi") { const v = s.ind("rsi14")[i]; txt = `<span class="tv-ind-name">RSI 14 close</span> <b style="color:${css("--ov3")}">${Number.isFinite(v) ? v.toFixed(2) : "∅"}</b>`; }
          if (paneKinds[k] === "macd") {
            const a = s.ind("macd")[i], b = s.ind("macdsig")[i], h2 = s.ind("macdhist")[i];
            txt = `<span class="tv-ind-name">MACD 12 26 close 9</span> <b class="${h2 >= 0 ? "up" : "down"}">${h2.toFixed(2)}</b> <b style="color:${css("--ov2")}">${a.toFixed(2)}</b> <b style="color:${css("--ov1")}">${b.toFixed(2)}</b>`;
          }
          const el = document.createElement("div");
          el.className = "tv-pane-legend";
          el.style.top = top + 4 + "px";
          el.innerHTML = txt;
          wrap.appendChild(el);
        }
        top += h + 1;
      });
    }
    function setLegend(i) { legend.innerHTML = legendHtml(i); paneLegends(i); }

    // ---------------------------------------------------------------- carga
    function load(newSpec) {
      spec = Object.assign({ tf: "D", type: "candles", overlays: [], markers: [], priceLines: [], drawings: [], watermark: false }, newSpec);
      s = M.series(spec.asset, spec.tf);
      const end = spec.end == null ? s.n - 1 : Math.min(spec.end, s.n - 1);
      if (main) chart.removeSeries(main);
      for (const x of extra) chart.removeSeries(x);
      extra = []; userLines = [];
      if (watermark) { watermark.detach(); watermark = null; }

      // Serie principal según el tipo de gráfico
      const t = spec.type;
      const src = t === "ha" ? s.ind("ha") : s;
      if (t === "line" || t === "area") {
        main = t === "line"
          ? chart.addSeries(LC.LineSeries, { color: css("--accent"), lineWidth: 2 })
          : chart.addSeries(LC.AreaSeries, { lineColor: css("--accent"), topColor: css("--area-top"), bottomColor: css("--area-bottom"), lineWidth: 2 });
        const d = new Array(end + 1);
        for (let i = 0; i <= end; i++) d[i] = { time: s.dates[i], value: s.c[i] };
        main.setData(d);
      } else {
        main = t === "bars"
          ? chart.addSeries(LC.BarSeries, { upColor: col.up, downColor: col.down, thinBars: false })
          : chart.addSeries(LC.CandlestickSeries, t === "hollow"
            ? { upColor: "rgba(0,0,0,0)", downColor: col.down, borderUpColor: col.up, borderDownColor: col.down, wickUpColor: col.up, wickDownColor: col.down, borderVisible: true }
            : { upColor: col.up, downColor: col.down, wickUpColor: col.up, wickDownColor: col.down, borderVisible: false });
        const d = new Array(end + 1);
        for (let i = 0; i <= end; i++) d[i] = { time: s.dates[i], open: src.o[i], high: src.h[i], low: src.l[i], close: src.c[i] };
        main.setData(d);
      }
      markersApi = LC.createSeriesMarkers(main, []);
      const volOn = spec.overlays.includes("vol");
      main.priceScale().applyOptions({ scaleMargins: { top: 0.14, bottom: volOn ? 0.24 : 0.08 } });

      const line = (color, data, opt = {}, pane = 0) => {
        const ser = chart.addSeries(LC.LineSeries, Object.assign({ color, lineWidth: 1.5, priceLineVisible: false, lastValueVisible: true, crosshairMarkerVisible: false }, opt), pane);
        ser.setData(data); extra.push(ser); return ser;
      };
      const pts = (arr) => { const d = []; for (let i = 0; i <= end; i++) if (Number.isFinite(arr[i])) d.push({ time: s.dates[i], value: arr[i] }); return d; };

      spec.overlays.filter(isMA).forEach((o, k) => line(css(maInfo(o, k).color), pts(s.ind(o))));
      if (spec.overlays.includes("bb")) {
        const c = css("--bb");
        line(c, pts(s.ind("bbu20")), { lineWidth: 1, lastValueVisible: false });
        line(css("--ov1"), pts(s.ind("bb20")), { lineWidth: 1, lastValueVisible: false });
        line(c, pts(s.ind("bbl20")), { lineWidth: 1, lastValueVisible: false });
      }
      if (volOn) {
        const vol = chart.addSeries(LC.HistogramSeries, { priceScaleId: "vol", priceFormat: { type: "volume" }, priceLineVisible: false, lastValueVisible: false });
        chart.priceScale("vol").applyOptions({ scaleMargins: { top: 0.8, bottom: 0 } });
        const d = []; for (let i = 0; i <= end; i++) d.push({ time: s.dates[i], value: s.v[i], color: s.c[i] >= s.o[i] ? col.upVol : col.downVol });
        vol.setData(d); extra.push(vol);
      }
      paneKinds = ["price"];
      let pane = 1;
      if (spec.overlays.includes("rsi")) {
        const ser = line(css("--ov3"), pts(s.ind("rsi14")), { lineWidth: 1.5 }, pane);
        for (const lvl of [70, 30]) ser.createPriceLine({ price: lvl, color: col.text, lineWidth: 1, lineStyle: LC.LineStyle.Dashed, axisLabelVisible: false, title: "" });
        paneKinds[pane] = "rsi"; pane++;
      }
      if (spec.overlays.includes("macd")) {
        const h = s.ind("macdhist");
        const hist = chart.addSeries(LC.HistogramSeries, { priceLineVisible: false, lastValueVisible: false }, pane);
        const d = []; for (let i = 0; i <= end; i++) if (Number.isFinite(h[i])) d.push({ time: s.dates[i], value: h[i], color: h[i] >= 0 ? col.upVol : col.downVol });
        hist.setData(d); extra.push(hist);
        line(css("--ov2"), pts(s.ind("macd")), {}, pane);
        line(css("--ov1"), pts(s.ind("macdsig")), {}, pane);
        paneKinds[pane] = "macd"; pane++;
      }
      // Proporciones de paneles: el precio ocupa la mayor parte, cada indicador inferior ~20 %
      const panes = chart.panes();
      panes.forEach((p, k) => p.setStretchFactor(k === 0 ? Math.max(1.6, 4 - panes.length) : 1));

      for (const p of spec.priceLines) main.createPriceLine({ price: p.price, color: p.color || css("--accent"), lineWidth: 1, lineStyle: LC.LineStyle.Dashed, axisLabelVisible: true, title: p.title || "" });
      for (const p of spec.drawings) addUserLine(p);

      const mk = (spec.markers || []).filter((m) => s.pos.has(m.date) && s.pos.get(m.date) <= end).map((m) => ({
        time: m.date, position: m.position || "aboveBar", shape: m.shape || (m.position === "belowBar" ? "arrowUp" : "arrowDown"),
        color: m.color || css("--accent"), text: m.text || "",
      })).sort((a, b) => (a.time < b.time ? -1 : 1));
      markersApi.setMarkers(mk);

      if (spec.watermark && LC.createTextWatermark) {
        watermark = LC.createTextWatermark(chart.panes()[0], { horzAlign: "center", vertAlign: "center",
          lines: [{ text: M.ticker(spec.asset), color: col.wm, fontSize: 44, fontStyle: "bold" }, { text: `${TF_LABEL[spec.tf]} · ${M.name(spec.asset)}`, color: col.wm, fontSize: 15 }] });
      }

      let last = end;
      if (spec.from || spec.to) {
        const a = s.indexOf(spec.from || s.dates[0]), b = spec.to ? Math.min(s.indexOf(spec.to), end) : end;
        chart.timeScale().setVisibleLogicalRange({ from: a - 0.5, to: b + 2.5 });
        last = b;
      } else {
        const n = Math.min(spec.bars || 120, end + 1);
        chart.timeScale().setVisibleLogicalRange({ from: end - n + 1, to: end + 5 });
      }
      selected = last;
      setLegend(last);
      // Las alturas de los paneles se conocen después del primer dibujado
      requestAnimationFrame(() => requestAnimationFrame(() => paneLegends(selected)));
    }

    function addUserLine(price) {
      userLines.push(main.createPriceLine({ price, color: css("--draw"), lineWidth: 2, lineStyle: LC.LineStyle.Solid, axisLabelVisible: true, title: "" }));
    }

    // ---------------------------------------------------------------- eventos
    function toIso(t) { return typeof t === "string" ? t : typeof t === "object" ? `${t.year}-${String(t.month).padStart(2, "0")}-${String(t.day).padStart(2, "0")}` : new Date(t * 1000).toISOString().slice(0, 10); }
    chart.subscribeCrosshairMove((p) => {
      if (!s) return;
      const i = p && p.time ? s.pos.get(toIso(p.time)) : selected;
      setLegend(i == null ? selected : i);
    });
    chart.subscribeClick((p) => {
      if (!s || !p) return;
      if (drawCb && p.point) {
        const price = main.coordinateToPrice(p.point.y);
        if (Number.isFinite(price)) { addUserLine(price); drawCb(price); }
        return;
      }
      if (!p.time) return;
      const i = s.pos.get(toIso(p.time));
      if (i == null) return;
      selected = i;
      setLegend(i);
      if (selectCb) selectCb(i, s);
    });
    let lastW = width();
    const onResize = () => {
      const w = width();
      if (host.isConnected && (w !== lastW || Math.abs(host.clientHeight - H()) > 2)) { lastW = w; host.style.height = H() + "px"; chart.resize(w, H()); }
    };
    window.addEventListener("resize", onResize);

    return {
      chart, load,
      onSelect(cb) { selectCb = cb; },
      onDrawTap(cb) { drawCb = cb; },
      series: () => s,
      resize: onResize,
      destroy() { window.removeEventListener("resize", onResize); chart.remove(); container.innerHTML = ""; },
    };
  }

  root.TV = { create, TF_LABEL };
})(window);
