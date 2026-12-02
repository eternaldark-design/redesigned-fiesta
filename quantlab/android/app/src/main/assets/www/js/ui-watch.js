/* Lista de seguimiento: símbolos con último precio, variación diaria y minigráfico de 60 días. */
(function () {
  "use strict";
  const { M, $, css, renderers, coin } = window.QL;

  function spark(values, up) {
    const W = 70, H = 20, lo = Math.min(...values), hi = Math.max(...values), span = hi - lo || 1;
    const d = values.map((v, i) => `${i ? "L" : "M"}${((i / (values.length - 1)) * W).toFixed(1)} ${(H - 1 - ((v - lo) / span) * (H - 2)).toFixed(1)}`).join("");
    return `<svg class="spark" viewBox="0 0 ${W} ${H}" aria-hidden="true"><path d="${d}" fill="none" stroke="${up ? css("--up") : css("--down")}" stroke-width="1.4"/></svg>`;
  }

  renderers.watch = function () {
    const last = M.series(M.assets[0]).dates.at(-1);
    $("#watch-root").innerHTML = `<div class="wl-head"><span>Símbolo</span><span>Último</span><span>Var %</span></div>
      ${M.assets.map((a) => {
        const q = M.quote(a), up = q.pct >= 0;
        return `<button class="wl-row" data-a="${a}"><span class="wl-sym">${coin(a)}<span style="min-width:0"><b>${M.ticker(a)}</b><span class="sub">${M.name(a)} / Dólar</span></span></span>
          <span class="wl-price">${M.fmtPx(q.last)}${spark(q.spark, q.spark.at(-1) >= q.spark[0])}</span>
          <span class="chip-chg ${up ? "up" : "down"}">${M.fmtPct(q.pct, 2)}</span></button>`;
      }).join("")}
      <p class="small muted" style="margin-top:12px">Precios diarios de cierre (00:00 UTC) al <b>${last}</b>, empaquetados en la app: no se actualizan solos ni son cotizaciones en vivo.
        El minigráfico muestra los últimos 60 días. Toca un símbolo para abrir su gráfico.</p>
      <div class="warn">Esta lista solo contiene monedas que todavía cotizan: mirar su pasado tiene sesgo de supervivencia (ver Más → Investigación).</div>`;
    $("#watch-root").addEventListener("click", (e) => { const b = e.target.closest("[data-a]"); if (b) window.QL.openChart(b.dataset.a); });
  };
})();
