/*
 * Acceso a las velas empaquetadas (diarias y semanales), indicadores en caché y un
 * "explicador" de velas en lenguaje sencillo. Funciones puras: se prueban también en Node.
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory;
  else root.makeMarket = factory;
})(typeof self !== "undefined" ? self : this, function makeMarket(OHLC, Q) {
  "use strict";
  const cache = {};

  function series(asset, tf = "D") {
    const key = asset + tf;
    if (cache[key]) return cache[key];
    const a = OHLC.assets[asset];
    let s;
    if (tf === "W" || tf === "M") {
      const w = Q.toPeriod(OHLC.dates, a.o, a.h, a.l, a.c, a.v, tf);
      s = { dates: w.dates, o: w.o, h: w.h, l: w.l, c: w.c, v: w.v, dailyIdx: w.idx };
    } else {
      s = { dates: OHLC.dates, o: a.o, h: a.h, l: a.l, c: a.c, v: a.v };
    }
    s.n = s.dates.length;
    s.asset = asset;
    s.tf = tf;
    s.pos = new Map(s.dates.map((d, i) => [d, i]));
    const ind = {};
    s.ind = (name) => {
      if (ind[name]) return ind[name];
      const [kind, p] = [name.replace(/\d+$/, ""), +(name.match(/\d+$/) || [0])[0]];
      if (kind === "sma") ind[name] = Q.sma(s.c, p);
      else if (kind === "ema") ind[name] = Q.ema(s.c, p);
      else if (kind === "rsi") ind[name] = Q.rsi(s.c, p || 14);
      else if (kind === "volavg") ind[name] = Q.rollingMean(s.v.map((x, i) => (i ? s.v[i - 1] : NaN)), p); // media de los p días ANTERIORES
      else if (kind === "rangeavg") ind[name] = Q.rollingMean(s.h.map((h, i) => (i ? (s.h[i - 1] - s.l[i - 1]) / s.c[i - 1] : NaN)), p);
      else if (kind === "bb") { const b = Q.bollinger(s.c, p || 20, 2); ind["bbu" + (p || 20)] = b.upper; ind["bbl" + (p || 20)] = b.lower; ind[name] = b.mid; }
      else if (kind === "bbu" || kind === "bbl") { s.ind("bb" + (p || 20)); return ind[name]; }
      else if (kind === "macd") { const m = Q.macd(s.c); ind.macd = m.macd; ind.macdsig = m.signal; ind.macdhist = m.hist; return ind.macd; }
      else if (kind === "macdsig" || kind === "macdhist") { s.ind("macd"); return ind[name]; }
      else if (kind === "ha") { const h = Q.heikinAshi(s.o, s.h, s.l, s.c); ind.ha = h; return h; }
      else throw new Error("indicador desconocido " + name);
      return ind[name];
    };
    // Índice de la primera vela con fecha >= date
    s.indexOf = (date) => {
      if (s.pos.has(date)) return s.pos.get(date);
      let lo = 0, hi = s.n - 1;
      while (lo < hi) { const m = (lo + hi) >> 1; if (s.dates[m] < date) lo = m + 1; else hi = m; }
      return lo;
    };
    cache[key] = s;
    return s;
  }

  const fmtPx = (v) => (v >= 1000 ? v.toLocaleString("es-PE", { maximumFractionDigits: 0 }) : v >= 1 ? v.toFixed(2) : v.toPrecision(4));
  const fmtPct = (v, d = 1) => (v >= 0 ? "+" : "") + (v * 100).toFixed(d).replace(".", ",") + " %";

  /** Clasificación simple de la forma de una vela (descriptiva, NO predictiva). */
  function shape(o, h, l, c) {
    const range = h - l, body = Math.abs(c - o);
    const upper = h - Math.max(o, c), lower = Math.min(o, c) - l;
    if (range <= 0) return { id: "plana", name: "Vela plana", text: "Apertura, máximo, mínimo y cierre casi iguales." };
    if (body <= 0.1 * range) return { id: "doji", name: "Doji", text: "Cuerpo casi inexistente: compradores y vendedores terminaron empatados. Se lee como indecisión." };
    if (upper + lower <= 0.1 * range) return { id: "marubozu", name: c > o ? "Marubozu alcista" : "Marubozu bajista",
      text: c > o ? "Casi sin mechas: los compradores dominaron de principio a fin." : "Casi sin mechas: los vendedores dominaron de principio a fin." };
    if (lower >= 2 * body && upper <= 0.5 * body) return { id: "martillo", name: "Martillo (mecha inferior larga)",
      text: "El precio cayó mucho durante el día y luego se recuperó: hubo compradores en la parte baja." };
    if (upper >= 2 * body && lower <= 0.5 * body) return { id: "estrella", name: "Estrella fugaz (mecha superior larga)",
      text: "El precio subió mucho durante el día y luego fue rechazado: hubo vendedores en la parte alta." };
    return { id: "normal", name: c > o ? "Vela alcista" : "Vela bajista", text: c > o ? "Cerró por encima de su apertura." : "Cerró por debajo de su apertura." };
  }

  /** Explicación en lenguaje sencillo de la vela i (todo con datos hasta esa vela). */
  function explain(asset, i, tf = "D") {
    const s = series(asset, tf);
    const o = s.o[i], h = s.h[i], l = s.l[i], c = s.c[i], v = s.v[i];
    const unit = tf === "W" ? "semana" : tf === "M" ? "mes" : "día";
    const sh = shape(o, h, l, c);
    const facts = [
      `Abrió en <b>${fmtPx(o)}</b>, llegó a un máximo de <b>${fmtPx(h)}</b>, a un mínimo de <b>${fmtPx(l)}</b> y cerró en <b>${fmtPx(c)}</b> USD.`,
      `Dentro de la vela, el precio se movió <b>${fmtPct((h - l) / l)}</b> entre el mínimo y el máximo.`,
    ];
    if (i > 0) facts.push(`Frente al cierre anterior, ${c >= s.c[i - 1] ? "subió" : "bajó"} <b>${fmtPct(c / s.c[i - 1] - 1)}</b>.`);
    const context = [];
    const va = s.ind("volavg20")[i];
    if (Number.isFinite(va) && va > 0) {
      const r = v / va;
      context.push(`Volumen: <b>${r.toFixed(1).replace(".", ",")}×</b> el promedio de las 20 velas anteriores${r > 2 ? " — un día de mucha actividad" : r < 0.5 ? " — poca actividad" : ""}.`);
    }
    const ra = s.ind("rangeavg20")[i];
    if (Number.isFinite(ra) && ra > 0) {
      const rr = (h - l) / c / ra;
      if (rr > 2) context.push(`Fue una vela <b>muy amplia</b>: su rango es ${rr.toFixed(1).replace(".", ",")}× el habitual.`);
    }
    const m50 = s.ind("sma50")[i];
    if (Number.isFinite(m50)) context.push(`El cierre estaba <b>${c > m50 ? "por encima" : "por debajo"}</b> de la media de 50 ${unit}s (${fmtPx(m50)}), ${c > m50 ? "lo que se suele leer como tendencia alcista" : "lo que se suele leer como tendencia bajista"}.`);
    const r14 = s.ind("rsi14")[i];
    if (Number.isFinite(r14)) context.push(`RSI(14) = <b>${r14.toFixed(0)}</b>: ${r14 >= 70 ? "zona de 'sobrecompra'" : r14 <= 30 ? "zona de 'sobreventa'" : "zona neutral"}.`);
    const back = tf === "W" ? 52 : tf === "M" ? 12 : 365;
    if (i >= back) {
      let mx = -Infinity; for (let k = i - back + 1; k <= i; k++) mx = Math.max(mx, s.h[k]);
      context.push(`Estaba <b>${fmtPct(c / mx - 1, 0)}</b> por debajo de su máximo del último año.`);
    }
    return { date: s.dates[i], tf, o, h, l, c, v, bullish: c >= o, shape: sh, facts, context,
             caveat: "Describir una vela es fácil; predecir la siguiente, no. Por sí solos, los patrones de velas tienen un poder predictivo débil." };
  }

  const names = OHLC.names || {};
  const ticker = (a) => a.replace("-", "");
  const name = (a) => names[a] || a.replace("-USD", "");
  /** Último precio, variación diaria y serie corta para la lista de seguimiento. */
  function quote(a) {
    const s = series(a), n = s.n;
    return { last: s.c[n - 1], chg: s.c[n - 1] - s.c[n - 2], pct: s.c[n - 1] / s.c[n - 2] - 1, date: s.dates[n - 1], spark: s.c.slice(n - 60) };
  }
  return { series, explain, shape, fmtPx, fmtPct, quote, ticker, name, assets: Object.keys(OHLC.assets), source: OHLC.source };
});
