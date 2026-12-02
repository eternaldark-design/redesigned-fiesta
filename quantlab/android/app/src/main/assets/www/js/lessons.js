/*
 * Clases de trading para principiantes. Cada lección tiene bloques (texto, gráficos con
 * velas reales, calculadoras) y un generador de práctica que crea preguntas a partir de
 * las mismas velas. Las cifras se CALCULAN con los datos: el texto no puede contradecir al gráfico.
 * Funciones puras (sin DOM): se prueban en Node con android/tests/lessons.test.js.
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory;
  else root.makeLessons = factory;
})(typeof self !== "undefined" ? self : this, function makeLessons(M, Q, R) {
  "use strict";
  const A = "BTC-USD";
  const px = M.fmtPx, pc = M.fmtPct;
  const pct0 = (v) => (v * 100).toFixed(0) + " %";

  // ---------------------------------------------------------------- utilidades
  function rng(seed) {
    let a = seed >>> 0;
    return function () { a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  }
  const randInt = (r, a, b) => a + Math.floor(r() * (b - a + 1));
  function shuffle(r, arr) { const a = arr.slice(); for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(r() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; }
  /** Crea una pregunta con opciones mezcladas. `correct` es el texto correcto. */
  function question(r, { prompt, correct, wrong, explain, chart }) {
    const options = shuffle(r, [correct, ...wrong]);
    return { prompt, options, answer: options.indexOf(correct), explain, chart };
  }
  const win = (s, i, before, after) => ({ from: s.dates[Math.max(0, i - before)], to: s.dates[Math.min(s.n - 1, i + after)] });
  function findIndex(r, lo, hi, cond, tries = 400) {
    for (let k = 0; k < tries; k++) { const i = randInt(r, lo, hi); if (cond(i)) return i; }
    return -1;
  }
  const maxOf = (a, i, j) => { let m = -Infinity; for (let k = i; k <= j; k++) m = Math.max(m, a[k]); return m; };
  const minOf = (a, i, j) => { let m = Infinity; for (let k = i; k <= j; k++) m = Math.min(m, a[k]); return m; };

  // Estadísticas que se citan en las lecciones (calculadas una sola vez)
  const S = M.series(A);
  const stats = (() => {
    const n = S.n;
    // Mayor caída y mayor subida diaria (apertura -> cierre)
    let iDown = 1, iUp = 1;
    for (let i = 1; i < n; i++) {
      if (S.c[i] / S.o[i] < S.c[iDown] / S.o[iDown]) iDown = i;
      if (S.c[i] / S.o[i] > S.c[iUp] / S.o[iUp]) iUp = i;
    }
    // Rupturas de rango de 60 días en los 30 días siguientes
    let up = 0, down = 0, both = 0, inside = 0, tot = 0;
    for (let i = 60; i < n - 30; i++) {
      const res = maxOf(S.h, i - 59, i), sup = minOf(S.l, i - 59, i);
      const u = maxOf(S.h, i + 1, i + 30) > res, d = minOf(S.l, i + 1, i + 30) < sup;
      tot++; if (u && d) both++; else if (u) up++; else if (d) down++; else inside++;
    }
    // RSI y retorno de los 30 días siguientes
    const rsi = S.ind("rsi14");
    const fwd = (i) => S.c[i + 30] / S.c[i] - 1;
    const all = [], lowR = [], highR = [];
    for (let i = 14; i < n - 30; i++) { all.push(fwd(i)); if (rsi[i] < 30) lowR.push(fwd(i)); if (rsi[i] > 70) highR.push(fwd(i)); }
    const desc = (a) => ({ n: a.length, mean: Q.mean(a), pos: a.filter((x) => x > 0).length / a.length,
                          worst: Math.min(...a), best: Math.max(...a) });
    // Cruces SMA20/SMA50
    const s20 = S.ind("sma20"), s50 = S.ind("sma50");
    const crosses = [];
    for (let i = 51; i < n; i++) {
      if (s20[i] > s50[i] && s20[i - 1] <= s50[i - 1]) crosses.push({ i, type: "up" });
      if (s20[i] < s50[i] && s20[i - 1] >= s50[i - 1]) crosses.push({ i, type: "down" });
    }
    return { iDown, iUp, breaks: { up: up / tot, down: down / tot, both: both / tot, inside: inside / tot },
             rsiAll: desc(all), rsiLow: desc(lowR), rsiHigh: desc(highR), crosses };
  })();

  function trendOf(s, a, b) {
    const ret = s.c[b] / s.c[a] - 1;
    const span = maxOf(s.h, a, b) / minOf(s.l, a, b) - 1;
    if (ret > 0.2) return { label: "Alcista", ret, span };
    if (ret < -0.2) return { label: "Bajista", ret, span };
    if (Math.abs(ret) < 0.08 && span < 0.35) return { label: "Lateral", ret, span };
    return null;
  }

  // ---------------------------------------------------------------- lecciones
  const L = [];

  // 1 ------------------------------------------------------------- velas
  L.push({
    id: "velas", title: "Qué es una vela japonesa", minutes: 5,
    summary: "Cómo leer apertura, máximo, mínimo y cierre en una sola figura.",
    blocks: () => {
      const d = M.explain(A, stats.iDown), u = M.explain(A, stats.iUp);
      return [
        { type: "text", html: `<p>Cada <b>vela</b> resume lo que hizo el precio en un período (aquí, un día que empieza y termina a las 00:00 UTC, o sea las 19:00 en Lima). Muestra cuatro precios: <b>apertura</b>, <b>máximo</b>, <b>mínimo</b> y <b>cierre</b> (en inglés, OHLC).</p>` },
        { type: "anatomy" },
        { type: "text", html: `<p>El <b>cuerpo</b> va de la apertura al cierre. Es <span class="up">verde</span> si el cierre quedó por encima de la apertura (vela alcista) y <span class="down">roja</span> si quedó por debajo (vela bajista). Las <b>mechas</b> marcan hasta dónde llegó el precio durante el día, aunque no se haya quedado ahí.</p>` },
        { type: "chart", asset: A, ...win(S, stats.iDown, 40, 20), overlays: ["vol"], markers: [{ date: d.date, text: "Mayor caída", position: "aboveBar" }],
          caption: `Ejemplo real: la mayor caída diaria de BTC en estos datos fue el <b>${d.date}</b>: abrió en ${px(d.o)} y cerró en ${px(d.c)} USD (${pc(d.c / d.o - 1)} en un solo día), con un volumen muy por encima de lo normal.` },
        { type: "chart", asset: A, ...win(S, stats.iUp, 40, 20), overlays: ["vol"], markers: [{ date: u.date, text: "Mayor subida", position: "belowBar" }],
          caption: `Y la mayor subida diaria: el <b>${u.date}</b>, de ${px(u.o)} a ${px(u.c)} USD (${pc(u.c / u.o - 1)}).` },
        { type: "tip", html: "En la pestaña <b>Gráfico</b> puedes tocar cualquier vela y la app te la explica." },
      ];
    },
    practice: (r) => {
      const qs = [];
      const i1 = findIndex(r, 400, S.n - 10, (i) => Math.abs(S.c[i] / S.o[i] - 1) > 0.015);
      qs.push(question(r, { prompt: `Mira la vela marcada (${S.dates[i1]}). ¿Es alcista o bajista?`,
        correct: S.c[i1] > S.o[i1] ? "Alcista (verde)" : "Bajista (roja)", wrong: [S.c[i1] > S.o[i1] ? "Bajista (roja)" : "Alcista (verde)"],
        explain: `Abrió en ${px(S.o[i1])} y cerró en ${px(S.c[i1])}: ${S.c[i1] > S.o[i1] ? "cierre mayor que la apertura → alcista" : "cierre menor que la apertura → bajista"}.`,
        chart: { asset: A, ...win(S, i1, 30, 0), markers: [{ date: S.dates[i1], text: "?", position: "aboveBar" }] } }));
      const distinct4 = (i) => new Set([S.o[i], S.h[i], S.l[i], S.c[i]].map(px)).size === 4;
      const i2 = findIndex(r, 400, S.n - 10, (i) => distinct4(i) && (S.h[i] - S.l[i]) / S.c[i] > 0.03);
      qs.push(question(r, { prompt: `En la vela marcada (${S.dates[i2]}), ¿cuál fue el precio de <b>cierre</b>?`,
        correct: px(S.c[i2]), wrong: [px(S.o[i2]), px(S.h[i2]), px(S.l[i2])],
        explain: `Apertura ${px(S.o[i2])}, máximo ${px(S.h[i2])}, mínimo ${px(S.l[i2])}, cierre ${px(S.c[i2])}. El cierre es el extremo del cuerpo opuesto a la apertura.`,
        chart: { asset: A, ...win(S, i2, 20, 0), markers: [{ date: S.dates[i2], text: "?", position: "aboveBar" }] } }));
      const i3 = findIndex(r, 400, S.n - 10, (i) => distinct4(i) && (S.h[i] - S.l[i]) / S.c[i] > 0.03);
      qs.push(question(r, { prompt: `¿Cuál fue el precio <b>mínimo</b> de la vela marcada (${S.dates[i3]})?`,
        correct: px(S.l[i3]), wrong: [px(S.o[i3]), px(S.h[i3]), px(S.c[i3])],
        explain: `El mínimo es el extremo inferior de la mecha de abajo: ${px(S.l[i3])}.`,
        chart: { asset: A, ...win(S, i3, 20, 0), markers: [{ date: S.dates[i3], text: "?", position: "belowBar" }] } }));
      qs.push(question(r, { prompt: "Una vela con una <b>mecha superior muy larga</b> y un cuerpo pequeño significa que…",
        correct: "El precio subió durante el período pero no logró mantenerse arriba",
        wrong: ["El precio va a caer mañana con seguridad", "Hubo poco volumen", "El cierre fue el máximo del día"],
        explain: "La mecha muestra hasta dónde llegó el precio; si es larga arriba y el cierre quedó lejos, hubo rechazo en la parte alta. Describe el pasado: no garantiza nada sobre mañana." }));
      return qs;
    },
  });

  // 2 ------------------------------------------------------------- tendencias
  const TREND_EX = [["2020-10-01", "2021-04-13"], ["2021-11-10", "2022-11-21"], ["2024-03-14", "2024-10-14"]];
  L.push({
    id: "tendencias", title: "Tendencias: alcista, bajista y lateral", minutes: 6,
    summary: "Reconocer la dirección general del precio sin adivinar el futuro.",
    blocks: () => {
      const out = [{ type: "text", html: `<p>Una <b>tendencia alcista</b> hace máximos y mínimos cada vez más altos; una <b>bajista</b>, cada vez más bajos; en una <b>lateral</b> el precio va y viene dentro de un rango. Mirar el gráfico semanal ayuda a no confundir el ruido diario con la tendencia.</p>` }];
      for (const [a, b] of TREND_EX) {
        const ia = S.indexOf(a), ib = S.indexOf(b);
        const ret = S.c[ib] / S.c[ia] - 1, span = maxOf(S.h, ia, ib) / minOf(S.l, ia, ib) - 1;
        out.push({ type: "chart", asset: A, from: S.dates[ia], to: S.dates[ib], overlays: ["sma50"],
          caption: `${S.dates[ia]} → ${S.dates[ib]}: ${pc(ret, 0)} de punta a punta; el precio se movió dentro de un rango de ${pct0(span)}. ${Math.abs(ret) < 0.15 ? "Mucho movimiento y poco avance neto: <b>lateral</b>." : ret > 0 ? "Máximos y mínimos crecientes: <b>alcista</b>." : "Máximos y mínimos decrecientes: <b>bajista</b>."}` });
      }
      out.push({ type: "warn", html: "Una tendencia solo se ve con claridad <b>después</b>. Mientras ocurre, cada corrección parece el fin de la tendencia, y cada rebote, el comienzo de una nueva." });
      return out;
    },
    practice: (r) => {
      const qs = [];
      const used = new Set();
      for (let k = 0; k < 3; k++) {
        let a = -1, t = null;
        for (let tries = 0; tries < 600 && !t; tries++) {
          a = randInt(r, 60, S.n - 95);
          const label = trendOf(S, a, a + 90);
          if (label && !used.has(label.label)) { t = label; used.add(label.label); }
        }
        if (!t) continue;
        qs.push(question(r, { prompt: "¿Qué tendencia tuvo el precio en estos 90 días?", correct: t.label,
          wrong: ["Alcista", "Bajista", "Lateral"].filter((x) => x !== t.label),
          explain: `De ${px(S.c[a])} a ${px(S.c[a + 90])} USD: ${pc(t.ret, 0)} en 90 días, con un rango total de ${pct0(t.span)}. Criterio de esta práctica: más de +20 % = alcista, menos de −20 % = bajista, menos de ±8 % = lateral.`,
          chart: { asset: A, from: S.dates[a], to: S.dates[a + 90], overlays: [] } }));
      }
      return qs;
    },
  });

  // 3 ------------------------------------------------------------- soportes y resistencias
  L.push({
    id: "soportes", title: "Soportes y resistencias", minutes: 6,
    summary: "Zonas donde el precio se frenó antes, y qué tan seguido se rompen.",
    blocks: () => {
      const i = S.indexOf("2024-08-05");
      const res = maxOf(S.h, i - 59, i), sup = minOf(S.l, i - 59, i);
      const b = stats.breaks;
      return [
        { type: "text", html: `<p>Una <b>resistencia</b> es un nivel donde el precio se frenó al subir (aparecieron vendedores); un <b>soporte</b>, uno donde se frenó al bajar (aparecieron compradores). Una forma simple y objetiva de marcarlos: el máximo y el mínimo de los últimos 60 días.</p>` },
        { type: "chart", asset: A, from: S.dates[i - 70], to: S.dates[Math.min(S.n - 1, i + 30)],
          priceLines: [{ price: res, title: "Resistencia 60 d", color: "#ef4f5a" }, { price: sup, title: "Soporte 60 d", color: "#1fae8f" }],
          markers: [{ date: S.dates[i], text: "Hoy", position: "belowBar" }],
          caption: `Al ${S.dates[i]}: resistencia ${px(res)} y soporte ${px(sup)} USD (máximo y mínimo de los 60 días previos).` },
        { type: "text", html: `<p><b>¿Qué tan fiables son?</b> En toda la historia de BTC de estos datos, en los 30 días siguientes el precio: rompió solo la resistencia el <b>${pct0(b.up)}</b> de las veces, perforó solo el soporte el <b>${pct0(b.down)}</b>, rompió ambos el <b>${pct0(b.both)}</b> y se quedó dentro del rango el <b>${pct0(b.inside)}</b>. Son zonas útiles para ubicar un stop, no muros.</p>` },
      ];
    },
    practice: (r) => {
      const qs = [];
      for (let k = 0; k < 3; k++) {
        const i = randInt(r, 120, S.n - 31);
        const res = maxOf(S.h, i - 59, i), sup = minOf(S.l, i - 59, i);
        const u = maxOf(S.h, i + 1, i + 30) > res, d = minOf(S.l, i + 1, i + 30) < sup;
        const truth = u && d ? "Rompió ambos niveles" : u ? "Rompió la resistencia (hacia arriba)" : d ? "Perforó el soporte (hacia abajo)" : "Se quedó dentro del rango";
        qs.push(question(r, {
          prompt: `Al ${S.dates[i]} (marcado), la resistencia de 60 días está en ${px(res)} y el soporte en ${px(sup)}. ¿Qué pasó en los <b>30 días siguientes</b>? (El futuro está oculto hasta que respondas.)`,
          correct: truth, wrong: ["Rompió ambos niveles", "Rompió la resistencia (hacia arriba)", "Perforó el soporte (hacia abajo)", "Se quedó dentro del rango"].filter((x) => x !== truth),
          explain: `Máximo de los 30 días siguientes: ${px(maxOf(S.h, i + 1, i + 30))}; mínimo: ${px(minOf(S.l, i + 1, i + 30))}. Nadie lo sabe de antemano: históricamente el precio se quedó dentro del rango el ${pct0(stats.breaks.inside)} de las veces.`,
          chart: { asset: A, from: S.dates[i - 70], to: S.dates[i], reveal: S.dates[i + 30],
                   priceLines: [{ price: res, title: "Resistencia", color: "#ef4f5a" }, { price: sup, title: "Soporte", color: "#1fae8f" }],
                   markers: [{ date: S.dates[i], text: "Hoy", position: "belowBar" }] } }));
      }
      return qs;
    },
  });

  // 4 ------------------------------------------------------------- volumen
  L.push({
    id: "volumen", title: "Volumen: cuánta gente participa", minutes: 4,
    summary: "Por qué una vela con mucho volumen pesa más que una con poco.",
    blocks: () => {
      const i = stats.iDown;
      const va = S.ind("volavg20")[i];
      return [
        { type: "text", html: `<p>El <b>volumen</b> es cuánto se negoció en el período. Se dibuja como barras debajo de las velas. Un movimiento grande con mucho volumen indica que participó mucha gente; uno con poco volumen es más frágil. Aquí se compara con el promedio de las 20 velas anteriores.</p>` },
        { type: "chart", asset: A, ...win(S, i, 60, 30), overlays: ["vol"], markers: [{ date: S.dates[i], text: (S.v[i] / va).toFixed(1) + "× volumen", position: "aboveBar" }],
          caption: `El ${S.dates[i]} el volumen fue ${(S.v[i] / va).toFixed(1).replace(".", ",")} veces el promedio: pánico de venta.` },
        { type: "warn", html: "El volumen de cripto en Yahoo suma lo reportado por varios exchanges y puede incluir volumen inflado. Úsalo para comparar días entre sí, no como cifra exacta." },
      ];
    },
    practice: (r) => {
      const qs = [];
      for (let k = 0; k < 3; k++) {
        const i = randInt(r, 100, S.n - 70);
        const va = S.ind("volavg20");
        const cands = [];
        while (cands.length < 3) { const j = randInt(r, i, i + 60); if (!cands.includes(j) && Number.isFinite(va[j])) cands.push(j); }
        const ratio = (j) => S.v[j] / va[j];
        const best = cands.reduce((a, b) => (ratio(b) > ratio(a) ? b : a));
        const label = (j) => S.dates[j];
        qs.push(question(r, { prompt: "¿Cuál de los tres días marcados tuvo el volumen más alto <b>respecto de su promedio</b>?",
          correct: label(best), wrong: cands.filter((j) => j !== best).map(label),
          explain: cands.map((j) => `${S.dates[j]}: ${ratio(j).toFixed(1).replace(".", ",")}× el promedio`).join(" · "),
          chart: { asset: A, from: S.dates[i], to: S.dates[i + 60], overlays: ["vol"],
                   markers: cands.map((j) => ({ date: S.dates[j], text: S.dates[j].slice(5), position: "aboveBar" })) } }));
      }
      return qs;
    },
  });

  // 5 ------------------------------------------------------------- medias móviles
  L.push({
    id: "medias", title: "Medias móviles y cruces", minutes: 7,
    summary: "Suavizar el ruido para ver la tendencia, y sus límites.",
    blocks: () => {
      const recent = stats.crosses.filter((x) => S.dates[x.i] >= "2023-01-01").slice(0, 6);
      const wf = R && R.phase2 ? R.phase2.walk_forward_bootstrap.table : null;
      return [
        { type: "text", html: `<p>Una <b>media móvil simple</b> de 50 días (SMA 50) es el promedio de los últimos 50 cierres. Sigue al precio con retraso y filtra el ruido. Cuando la media rápida (20) cruza por encima de la lenta (50) se habla de <b>cruce alcista</b>; por debajo, de <b>cruce bajista</b>.</p>` },
        { type: "chart", asset: A, from: "2023-01-01", to: "2024-12-31", overlays: ["sma20", "sma50"],
          markers: recent.map((x) => ({ date: S.dates[x.i], text: x.type === "up" ? "Cruce ↑" : "Cruce ↓", position: x.type === "up" ? "belowBar" : "aboveBar", color: x.type === "up" ? "#1fae8f" : "#ef4f5a" })),
          caption: "SMA 20 (naranja) y SMA 50 (azul) con sus cruces. Fíjate en cuántos cruces llegan tarde o se dan la vuelta enseguida (\"señales falsas\")." },
        { type: "text", html: wf ? `<p><b>¿Funciona como estrategia?</b> En nuestras pruebas, el cruce de medias re-optimizado cada 6 meses (walk-forward) rindió <b>${(wf["Cruce de medias (WF)"].cagr * 100).toFixed(1).replace(".", ",")} %</b> anual frente a <b>${(wf["Comprar y mantener"].cagr * 100).toFixed(1).replace(".", ",")} %</b> de comprar y mantener BTC, con costos. Puedes probarlo en la pestaña Estrategias.</p>` : "" },
      ];
    },
    practice: (r) => {
      const qs = [];
      const s50 = S.ind("sma50");
      const i1 = findIndex(r, 200, S.n - 1, (i) => Math.abs(S.c[i] / s50[i] - 1) > 0.03);
      qs.push(question(r, { prompt: `El ${S.dates[i1]} (marcado), ¿el cierre estaba por encima o por debajo de la SMA 50 (línea azul)?`,
        correct: S.c[i1] > s50[i1] ? "Por encima" : "Por debajo", wrong: [S.c[i1] > s50[i1] ? "Por debajo" : "Por encima"],
        explain: `Cierre ${px(S.c[i1])} vs. SMA 50 ${px(s50[i1])}.`,
        chart: { asset: A, ...win(S, i1, 90, 0), overlays: ["sma50"], markers: [{ date: S.dates[i1], text: "?", position: "aboveBar" }] } }));
      for (let k = 0; k < 2; k++) {
        let i, truth;
        if (r() < 0.7) { const x = stats.crosses[randInt(r, 0, stats.crosses.length - 1)]; i = x.i; truth = x.type === "up" ? "Cruce alcista (la SMA 20 pasa por encima)" : "Cruce bajista (la SMA 20 pasa por debajo)"; }
        else { i = findIndex(r, 200, S.n - 1, (j) => !stats.crosses.some((x) => Math.abs(x.i - j) < 5)); truth = "Ningún cruce"; }
        qs.push(question(r, { prompt: `En la vela marcada (${S.dates[i]}), ¿qué ocurrió entre la SMA 20 (naranja) y la SMA 50 (azul)?`,
          correct: truth, wrong: ["Cruce alcista (la SMA 20 pasa por encima)", "Cruce bajista (la SMA 20 pasa por debajo)", "Ningún cruce"].filter((x) => x !== truth),
          explain: `SMA 20: ${px(S.ind("sma20")[i - 1])} → ${px(S.ind("sma20")[i])}; SMA 50: ${px(s50[i - 1])} → ${px(s50[i])}.`,
          chart: { asset: A, ...win(S, i, 60, 10), overlays: ["sma20", "sma50"], markers: [{ date: S.dates[i], text: "?", position: "aboveBar" }] } }));
      }
      return qs;
    },
  });

  // 6 ------------------------------------------------------------- RSI
  L.push({
    id: "rsi", title: "RSI: ¿sobrecompra y sobreventa?", minutes: 6,
    summary: "Un oscilador popular y lo que dicen realmente los datos.",
    blocks: () => {
      const a = stats.rsiAll, lo = stats.rsiLow, hi = stats.rsiHigh;
      return [
        { type: "text", html: `<p>El <b>RSI</b> (índice de fuerza relativa) compara las subidas con las bajadas de los últimos 14 días y da un número de 0 a 100. Por convención, más de 70 se llama "sobrecompra" y menos de 30, "sobreventa".</p>` },
        { type: "chart", asset: A, from: "2022-01-01", to: "2023-03-31", overlays: ["rsi"], caption: "Panel inferior: RSI(14) con las líneas de 30 y 70." },
        { type: "table", head: ["Situación (BTC, diario)", "Días", "Retorno medio 30 d", "% de veces que subió"],
          rows: [["Todos los días", a.n, pc(a.mean), pct0(a.pos)], ["RSI < 30 (sobreventa)", lo.n, pc(lo.mean), pct0(lo.pos)], ["RSI > 70 (sobrecompra)", hi.n, pc(hi.mean), pct0(hi.pos)]],
          caption: "Retorno de los 30 días siguientes en toda la historia de estos datos. Los días se solapan, así que la evidencia es más débil de lo que parece por la cantidad." },
        { type: "warn", html: `"Sobreventa" no significa "va a subir": tras un RSI < 30 el precio llegó a caer hasta ${pc(lo.worst, 0)} en los 30 días siguientes. Un indicador describe el pasado reciente; no es una señal de compra por sí solo.` },
      ];
    },
    practice: (r) => {
      const qs = [];
      const rs = S.ind("rsi14");
      const zones = ["Sobreventa (menos de 30)", "Neutral (entre 30 y 70)", "Sobrecompra (más de 70)"];
      const zoneOf = (v) => (v < 30 ? zones[0] : v > 70 ? zones[2] : zones[1]);
      const wanted = shuffle(r, [0, 1, 2]);
      for (const z of wanted.slice(0, 2)) {
        const i = findIndex(r, 100, S.n - 1, (j) => zoneOf(rs[j]) === zones[z] && Math.abs(rs[j] - 30) > 3 && Math.abs(rs[j] - 70) > 3);
        if (i < 0) continue;
        qs.push(question(r, { prompt: `Mira el panel del RSI. El ${S.dates[i]} (marcado), ¿en qué zona estaba?`,
          correct: zoneOf(rs[i]), wrong: zones.filter((x) => x !== zoneOf(rs[i])),
          explain: `RSI(14) = ${rs[i].toFixed(1).replace(".", ",")}.`,
          chart: { asset: A, ...win(S, i, 80, 0), overlays: ["rsi"], markers: [{ date: S.dates[i], text: "?", position: "aboveBar" }] } }));
      }
      qs.push(question(r, { prompt: "En estos datos de BTC, después de un RSI por debajo de 30, el precio a 30 días…",
        correct: `Subió en ${pct0(stats.rsiLow.pos)} de los casos, pero con caídas de hasta ${pc(stats.rsiLow.worst, 0)}`,
        wrong: ["Siempre subió", "Siempre siguió bajando", "No se puede saber nada de los datos"],
        explain: "Ninguna regla simple funciona \"siempre\". Por eso hay que medir con datos y costos, y usar stops." }));
      return qs;
    },
  });

  // 7 ------------------------------------------------------------- riesgo
  L.push({
    id: "riesgo", title: "Gestión del riesgo: tamaño de posición y stop", minutes: 8,
    summary: "La lección más importante: cuánto arriesgar en cada operación.",
    blocks: () => {
      const i = S.indexOf("2024-06-01");
      const entry = S.c[i], stop = entry * 0.92;
      let hit = -1; for (let k = i + 1; k <= Math.min(S.n - 1, i + 60); k++) if (S.l[k] <= stop) { hit = k; break; }
      return [
        { type: "text", html: `<p>Los profesionales deciden primero <b>cuánto están dispuestos a perder</b> si se equivocan, por ejemplo el 1 % del capital. Luego colocan un <b>stop loss</b> (precio de salida si el mercado va en contra) y de ahí calculan el tamaño:</p>
          <p class="formula">Tamaño = (Capital × % de riesgo) ÷ (Entrada − Stop)</p>
          <p>Así, aunque te equivoques 10 veces seguidas, pierdes cerca del 10 % y no el 100 %.</p>` },
        { type: "riskcalc" },
        { type: "chart", asset: A, from: S.dates[i - 30], to: S.dates[Math.min(S.n - 1, i + 60)],
          priceLines: [{ price: entry, title: "Entrada", color: "#2f7de1" }, { price: stop, title: "Stop −8 %", color: "#ef4f5a" }],
          markers: [{ date: S.dates[i], text: "Entrada", position: "belowBar" }].concat(hit > 0 ? [{ date: S.dates[hit], text: "Stop", position: "aboveBar", color: "#ef4f5a" }] : []),
          caption: `Ejemplo hipotético: entrada el ${S.dates[i]} a ${px(entry)} con stop 8 % abajo (${px(stop)}). ${hit > 0 ? `El stop se activó el ${S.dates[hit]}: la pérdida quedó acotada al riesgo planeado (más el deslizamiento).` : "El stop no se activó en los 60 días siguientes."}` },
        { type: "warn", html: "En cripto, el precio puede saltar por encima de tu stop (deslizamiento), sobre todo en caídas bruscas. Y nunca uses dinero que necesites, ni apalancamiento si estás aprendiendo." },
      ];
    },
    practice: (r) => {
      const qs = [];
      for (let k = 0; k < 3; k++) {
        const cap = randInt(r, 2, 40) * 500;
        const i = randInt(r, 400, S.n - 1);
        const entry = Math.round(S.c[i]);
        const sPct = [0.03, 0.05, 0.08, 0.1][randInt(r, 0, 3)];
        const riskPct = [0.01, 0.02][randInt(r, 0, 1)];
        const stop = Math.round(entry * (1 - sPct));
        const units = (cap * riskPct) / (entry - stop);
        const pos = units * entry;
        const f = (v) => "USD " + Math.round(v).toLocaleString("es-PE");
        const wrongs = [cap * riskPct, cap, Math.min(cap, cap * sPct)].map(f).filter((x) => x !== f(pos));
        qs.push(question(r, { prompt: `Capital: <b>${f(cap)}</b>. Quieres arriesgar como máximo el <b>${riskPct * 100} %</b>. Compras BTC a <b>${px(entry)}</b> con stop en <b>${px(stop)}</b>. ¿De cuánto debería ser la posición?`,
          correct: f(pos), wrong: Array.from(new Set(wrongs)).slice(0, 3),
          explain: `Riesgo en USD = ${f(cap)} × ${riskPct * 100} % = ${f(cap * riskPct)}. Distancia al stop = ${px(entry - stop)} por BTC. Unidades = ${f(cap * riskPct)} ÷ ${px(entry - stop)} = ${units.toFixed(4)} BTC → posición ≈ ${f(pos)}.${pos > cap ? " Ojo: supera tu capital, así que necesitarías apalancamiento. Mejor un stop más amplio o arriesgar menos." : ""}` }));
      }
      return qs;
    },
  });

  // 8 ------------------------------------------------------------- costos y sesgos
  L.push({
    id: "costos", title: "Costos, sesgos y por qué la mayoría pierde", minutes: 7,
    summary: "Lo que los videos de \"estrategias ganadoras\" no te cuentan.",
    blocks: () => {
      const p2 = R && R.phase2;
      const cs = p2 ? p2.cost_sensitivity.filter((x) => x.estrategia === "Cruce de medias 10/50" && x["período"].startsWith("2018")) : [];
      const sv = p2 ? p2.survivorship.table : null;
      const out = [
        { type: "text", html: `<p><b>1. Costos.</b> Cada operación paga comisión y spread (la diferencia entre el precio de compra y el de venta). Operar a diario multiplica esos costos.</p>` },
      ];
      if (cs.length) out.push({ type: "table", head: ["Dónde operas (supuesto)", "CAGR cruce 10/50", "Costo/año"],
        rows: cs.map((x) => [x.costos === "local_broker_retail" ? "App/bróker con spread ~1 %" : x.costos === "global_exchange_taker" ? "Exchange internacional" : "Fijo 0,2 %", pc(x.cagr), pc(x.cost_drag_annual).replace("+", "")]),
        caption: "Misma estrategia, mismas velas; solo cambian los costos (BTC 2018→)." });
      out.push({ type: "text", html: `<p><b>2. Sobreajuste.</b> Si pruebas 100 combinaciones de parámetros, alguna "gana" por azar. Por eso validamos fuera de muestra (walk-forward) y medimos la probabilidad de sobreajuste (PBO).</p>
        <p><b>3. Sesgo de supervivencia.</b> ${sv ? `Si eliges las criptos que hoy son grandes, el pasado se ve mejor de lo que fue: igual peso en las supervivientes rindió ${pc(sv["Igual peso supervivientes de hoy (fase 1)"].cagr)} anual, pero con las del top 20 de 2018 solo ${pc(sv["Igual peso top-20 de 2018 (point-in-time)"].cagr)}.` : ""}</p>
        <p><b>4. Mirar el futuro sin querer.</b> Usar el cierre de hoy para "comprar hoy al abrir" es trampa. En esta app, toda decisión se ejecuta después de la vela que la generó.</p>` });
      return out;
    },
    practice: (r) => {
      const p2 = R && R.phase2;
      const qs = [];
      qs.push(question(r, { prompt: "Pruebas 50 combinaciones de una estrategia y la mejor ganó 80 % anual en el pasado. ¿Qué es lo más probable?",
        correct: "Parte de ese resultado es suerte por haber probado muchas: hay que validarla fuera de muestra",
        wrong: ["Ganará 80 % anual en el futuro", "Es una estrategia sin riesgo", "Hay que usar apalancamiento para ganar más"],
        explain: "Es el sobreajuste. Con 50 intentos, el mejor resultado está inflado por azar; el walk-forward y el PBO ayudan a medirlo." }));
      qs.push(question(r, { prompt: "¿Por qué una estrategia que opera todos los días puede perder aunque \"acierte\" más de la mitad de las veces?",
        correct: "Porque los costos (comisión + spread) se acumulan en cada operación",
        wrong: ["Porque el mercado sabe lo que haces", "Porque acertar la mitad siempre gana", "Porque el volumen es bajo"],
        explain: p2 ? "En nuestras pruebas, con una app de spread ~1 %, el cruce de medias pagó más del 10 % anual solo en costos." : "Los costos se suman en cada operación." }));
      qs.push(question(r, { prompt: "Un curso te muestra una cartera de las 8 criptos más grandes HOY y su rendimiento desde 2018. ¿Qué problema tiene?",
        correct: "Sesgo de supervivencia: en 2018 nadie sabía cuáles sobrevivirían",
        wrong: ["Ninguno, los datos son reales", "Que 8 monedas son pocas", "Que no incluye el RSI"],
        explain: "Hay que elegir el universo con la información disponible en la fecha de inicio (\"point-in-time\")." }));
      return qs;
    },
  });

  // 9 ------------------------------------------------------------- plan
  L.push({
    id: "plan", title: "Tu plan de trading y cómo practicar", minutes: 5,
    summary: "Reglas escritas antes de operar, y práctica sin dinero real.",
    blocks: () => [
      { type: "text", html: `<p>Un <b>plan de trading</b> responde por escrito, <i>antes</i> de operar:</p>
        <ul class="clean"><li>¿Qué condición exacta me hace entrar?</li><li>¿Dónde está mi stop y cuánto arriesgo (1 %)?</li><li>¿Cuándo salgo con ganancia?</li><li>¿Cuánto puedo perder en total antes de parar y revisar?</li><li>¿Cómo lo comparo con simplemente comprar y mantener?</li></ul>
        <p>Después: <b>practica sin dinero</b>. La pestaña <b>Práctica</b> te muestra velas reales de una fecha al azar, oculta el futuro y te deja operar vela a vela. Al final te compara con comprar y mantener. Repite muchas veces: un buen resultado aislado puede ser suerte.</p>` },
      { type: "warn", html: "Ninguna app, curso o indicador puede asegurarte ganancias. Si un día decides operar con dinero real, empieza con montos que puedas perder, y con montos importantes consulta a un profesional regulado (SMV)." },
    ],
    practice: (r) => [
      question(r, { prompt: "¿Cuándo se debe definir el stop loss?", correct: "Antes de entrar en la operación",
        wrong: ["Cuando ya se está perdiendo", "Nunca, porque el precio siempre vuelve", "Solo si la operación es grande"],
        explain: "Si lo decides después, decides con miedo o con esperanza, no con un plan." }),
      question(r, { prompt: "Practicaste 3 veces en el modo Práctica y ganaste las 3. ¿Qué concluyes?",
        correct: "Todavía nada: 3 resultados son muy pocos para distinguir habilidad de suerte",
        wrong: ["Que ya estoy listo para operar con todo mi capital", "Que el método es infalible", "Que debo usar apalancamiento"],
        explain: "Necesitas muchas repeticiones y compararte siempre contra comprar y mantener." }),
      question(r, { prompt: "¿Contra qué deberías comparar siempre tu resultado?", correct: "Contra comprar y mantener el mismo activo en el mismo período",
        wrong: ["Contra lo que gana un amigo", "Contra el mejor trader de internet", "Contra nada: si gané, está bien"],
        explain: "Si no superas a la alternativa pasiva, después de costos y con menos riesgo, operar no te aporta." }),
    ],
  });

  return { list: L, stats, rng };
});
