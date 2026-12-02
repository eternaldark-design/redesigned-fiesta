/* Pestaña Clases: lista de lecciones, contenido con gráficos reales y prácticas con las mismas velas. */
(function () {
  "use strict";
  const { M, LS, $, store, table, renderers } = window.QL;
  const root = () => $("#learn-root");
  const progress = () => store.get("ql_progress", {});

  function chartSpec(c) {
    return { asset: c.asset || "BTC-USD", tf: c.tf || "D", from: c.from, to: c.to, overlays: c.overlays || [],
             markers: c.markers || [], priceLines: c.priceLines || [] };
  }
  function mountChart(el, c, height = 250) {
    const tv = window.TV.create(el, M, { height });
    const s = M.series(c.asset || "BTC-USD", c.tf || "D");
    // Si hay "reveal", el futuro queda oculto: solo se cargan velas hasta `to`
    tv.load(Object.assign(chartSpec(c), { end: c.reveal ? s.indexOf(c.to) : undefined }));
    return tv;
  }

  // ------------------------------------------------------------ lista
  function renderList() {
    const pr = progress();
    const done = LS.list.filter((l) => pr[l.id] && pr[l.id].done).length;
    root().innerHTML = `<h2>Clases de trading para principiantes</h2>
      <p class="small muted">Cada clase usa velas reales de BTC (las mismas del gráfico) y termina con una práctica que se genera con esas velas: cada vez que la repites, te toca un caso distinto.</p>
      <div class="card" style="padding:12px 14px"><div class="small">Progreso: <b class="ink">${done} de ${LS.list.length}</b> clases completadas</div>
        <div class="progress"><div style="width:${(done / LS.list.length) * 100}%"></div></div></div>
      <div class="lesson-list">${LS.list.map((l, k) => {
        const p = pr[l.id];
        return `<button class="lesson-item ${p && p.done ? "done" : ""}" data-id="${l.id}"><span class="lesson-num">${p && p.done ? "✓" : k + 1}</span>
          <span><b>${l.title}</b><span class="small muted">${l.summary}</span></span><span class="small muted">${l.minutes} min${p && p.best != null ? `<br>${Math.round(p.best * 100)} %` : ""}</span></button>`;
      }).join("")}</div>
      <div class="warn">Estas clases son educativas. Aprender a leer un gráfico no garantiza ganar dinero: la mayoría de quienes operan a corto plazo pierden frente a comprar y mantener, sobre todo por costos y sesgos.</div>`;
    root().querySelectorAll(".lesson-item").forEach((b) => b.addEventListener("click", () => openLesson(b.dataset.id)));
  }

  // ------------------------------------------------------------ bloques especiales
  function anatomySvg() {
    const up = window.QL.css("--up"), down = window.QL.css("--down"), mu = window.QL.css("--muted"), ink = window.QL.css("--ink");
    const lbl = (x, y, t, anchor = "start") => `<text x="${x}" y="${y}" fill="${ink}" font-size="11" text-anchor="${anchor}">${t}</text>`;
    const tick = (x1, x2, y) => `<line x1="${x1}" x2="${x2}" y1="${y}" y2="${y}" stroke="${mu}" stroke-dasharray="3 3"/>`;
    return `<svg viewBox="0 0 400 210" role="img" aria-label="Anatomía de una vela alcista y una bajista">
      <line x1="90" x2="90" y1="20" y2="180" stroke="${up}" stroke-width="3"/><rect x="72" y="60" width="36" height="80" rx="3" fill="${up}"/>
      ${tick(112, 136, 20)}${lbl(140, 24, "Máximo")}${tick(112, 136, 60)}${lbl(140, 64, "Cierre")}${tick(112, 136, 140)}${lbl(140, 144, "Apertura")}${tick(112, 136, 180)}${lbl(140, 184, "Mínimo")}
      ${lbl(90, 204, "Alcista", "middle")}
      <line x1="320" x2="320" y1="30" y2="175" stroke="${down}" stroke-width="3"/><rect x="302" y="50" width="36" height="100" rx="3" fill="${down}"/>
      ${tick(270, 298, 30)}${lbl(266, 34, "Máximo", "end")}${tick(270, 298, 50)}${lbl(266, 54, "Apertura", "end")}${tick(270, 298, 150)}${lbl(266, 154, "Cierre", "end")}${tick(270, 298, 175)}${lbl(266, 179, "Mínimo", "end")}
      ${lbl(320, 204, "Bajista", "middle")}
      ${lbl(4, 34, "mecha")}<path d="M40 31 L86 31" stroke="${mu}"/>${lbl(4, 104, "cuerpo")}<path d="M44 100 L70 100" stroke="${mu}"/>
    </svg>`;
  }
  function riskCalc(el) {
    el.innerHTML = `<div class="card"><h3 style="margin-top:0">Calculadora de tamaño de posición</h3>
      <div class="grid2">
        <label class="field">Capital (USD)<input type="number" id="rc-cap" value="10000" inputmode="decimal"></label>
        <label class="field">Riesgo por operación (%)<input type="number" id="rc-risk" value="1" step="0.5" inputmode="decimal"></label>
        <label class="field">Precio de entrada<input type="number" id="rc-entry" value="${Math.round(M.series("BTC-USD").c.at(-1))}" inputmode="decimal"></label>
        <label class="field">Stop loss<input type="number" id="rc-stop" value="${Math.round(M.series("BTC-USD").c.at(-1) * 0.93)}" inputmode="decimal"></label>
      </div><div id="rc-out" class="kpis"></div></div>`;
    const f = () => {
      const cap = +$("#rc-cap", el).value, risk = +$("#rc-risk", el).value / 100, e = +$("#rc-entry", el).value, s = +$("#rc-stop", el).value;
      const out = $("#rc-out", el);
      if (!(cap > 0 && risk > 0 && e > 0 && s > 0) || s >= e) { out.innerHTML = `<div class="kpi" style="grid-column:1/-1"><div class="k">El stop debe estar por debajo de la entrada (posición compradora).</div></div>`; return; }
      const units = (cap * risk) / (e - s), pos = units * e;
      out.innerHTML = `<div class="kpi"><div class="k">Cantidad</div><div class="v">${units.toFixed(5)}</div><div class="d">unidades del activo</div></div>
        <div class="kpi"><div class="k">Valor de la posición</div><div class="v">${window.QL.usd(pos)}</div><div class="d">${(pos / cap * 100).toFixed(0)} % del capital${pos > cap ? " — supera tu capital" : ""}</div></div>
        <div class="kpi"><div class="k">Pérdida si salta el stop</div><div class="v neg">${window.QL.usd(cap * risk)}</div><div class="d">más deslizamiento y comisiones</div></div>
        <div class="kpi"><div class="k">Distancia al stop</div><div class="v">${((1 - s / e) * 100).toFixed(1).replace(".", ",")} %</div><div class="d">por debajo de la entrada</div></div>`;
    };
    el.querySelectorAll("input").forEach((i) => i.addEventListener("input", f));
    f();
  }

  // ------------------------------------------------------------ lección
  function openLesson(id) {
    const L = LS.list.find((x) => x.id === id), k = LS.list.indexOf(L);
    const blocks = L.blocks();
    root().innerHTML = `<button class="back" id="l-back">‹ Todas las clases</button>
      <h2 style="margin-top:0">${k + 1}. ${L.title}</h2><p class="small muted">${L.minutes} min · ${L.summary}</p>
      <div id="l-blocks"></div>
      <div class="card"><h3 style="margin-top:0">Práctica con velas reales</h3><p class="small muted">Preguntas generadas con los datos. Si fallas, la explicación te muestra los números.</p>
      <button class="primary" id="l-start">Empezar práctica</button><div id="l-quiz"></div></div>
      ${k + 1 < LS.list.length ? `<button class="secondary" id="l-next">Siguiente clase: ${LS.list[k + 1].title} ›</button>` : `<button class="secondary" id="l-practice">Ir a la Práctica con velas ›</button>`}`;
    window.scrollTo(0, 0);
    $("#l-back").addEventListener("click", renderList);
    if ($("#l-next")) $("#l-next").addEventListener("click", () => openLesson(LS.list[k + 1].id));
    if ($("#l-practice")) $("#l-practice").addEventListener("click", () => window.QL.go("practice"));
    const host = $("#l-blocks");
    for (const b of blocks) {
      const el = document.createElement("div");
      host.appendChild(el);
      if (b.type === "text") el.innerHTML = b.html;
      else if (b.type === "warn") el.innerHTML = `<div class="warn">${b.html}</div>`;
      else if (b.type === "tip") el.innerHTML = `<div class="tip">${b.html}</div>`;
      else if (b.type === "anatomy") el.innerHTML = `<div class="anatomy">${anatomySvg()}</div>`;
      else if (b.type === "table") el.innerHTML = table(b.head, b.rows, b.caption);
      else if (b.type === "riskcalc") riskCalc(el);
      else if (b.type === "chart") {
        el.innerHTML = `<div class="chart-box"></div><p class="small muted">${b.caption || ""}</p>`;
        mountChart(el.firstElementChild, b);
      }
    }
    $("#l-start").addEventListener("click", () => startQuiz(L));
  }

  // ------------------------------------------------------------ práctica (quiz)
  function startQuiz(L) {
    const seed = (Date.now() % 1e9) | 0;
    const qs = L.practice(LS.rng(seed));
    let k = 0, correct = 0;
    $("#l-start").hidden = true;
    const box = $("#l-quiz");
    function show() {
      const q = qs[k];
      box.innerHTML = `<div class="small muted" style="margin-top:6px">Pregunta ${k + 1} de ${qs.length}</div>
        <p>${q.prompt}</p>${q.chart ? `<div class="chart-box" id="qz-chart"></div>` : ""}
        <div class="quiz-opts">${q.options.map((o, j) => `<button class="quiz-opt" data-j="${j}">${o}</button>`).join("")}</div><div id="qz-fb"></div>`;
      let tv = null;
      if (q.chart) tv = mountChart($("#qz-chart"), q.chart, 240);
      box.querySelectorAll(".quiz-opt").forEach((b) => b.addEventListener("click", () => {
        const j = +b.dataset.j, ok = j === q.answer;
        if (ok) correct++;
        box.querySelectorAll(".quiz-opt").forEach((x) => { x.disabled = true; if (+x.dataset.j === q.answer) x.classList.add("right"); });
        if (!ok) b.classList.add("wrong");
        $("#qz-fb").innerHTML = `<div class="feedback ${ok ? "ok" : "no"}"><b>${ok ? "¡Correcto!" : "No es correcto."}</b> ${q.explain}</div>
          <button class="primary" id="qz-next">${k + 1 < qs.length ? "Siguiente pregunta" : "Ver resultado"}</button>`;
        if (q.chart && q.chart.reveal && tv) { // revela qué pasó después
          const sr = M.series(q.chart.asset || "BTC-USD", q.chart.tf || "D");
          tv.load(Object.assign(chartSpec(q.chart), { to: q.chart.reveal, end: sr.indexOf(q.chart.reveal) }));
        }
        $("#qz-next").addEventListener("click", () => { k++; if (k < qs.length) show(); else finish(); });
      }));
    }
    function finish() {
      const score = correct / qs.length;
      const pr = progress();
      const prev = pr[L.id] || {};
      pr[L.id] = { done: true, best: Math.max(score, prev.best || 0), attempts: (prev.attempts || 0) + 1 };
      store.set("ql_progress", pr);
      box.innerHTML = `<div class="feedback ${score >= 0.6 ? "ok" : "no"}" style="margin-top:10px"><b>${correct} de ${qs.length} correctas (${Math.round(score * 100)} %).</b>
        ${score >= 0.6 ? "Clase completada." : "Repasa la clase e inténtalo otra vez: te tocarán velas distintas."}</div>
        <button class="primary" id="qz-again">Otra práctica (velas nuevas)</button>`;
      $("#qz-again").addEventListener("click", () => startQuiz(L));
    }
    show();
  }

  renderers.learn = renderList;
})();
