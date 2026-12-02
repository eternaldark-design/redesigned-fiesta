/* Menú Más: estrategias, investigación, tema y aviso. */
(function () {
  "use strict";
  const { $, renderers } = window.QL;
  const I = {
    sim: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M3 3v18h18"/><path d="M7 15l4-4 3 3 6-7"/></svg>',
    res: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M4 4h16v16H4z"/><path d="M4 9h16M9 9v11"/></svg>',
    q: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="2"/><ellipse cx="12" cy="12" rx="10" ry="4"/><ellipse cx="12" cy="12" rx="10" ry="4" transform="rotate(60 12 12)"/><ellipse cx="12" cy="12" rx="10" ry="4" transform="rotate(120 12 12)"/></svg>',
    what: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6V14M12 17v.5"/></svg>',
    theme: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>',
    info: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 3l9 16H3z"/><path d="M12 10v4M12 17v.5"/></svg>',
  };
  const row = (id, icon, title, sub) => `<button class="menu-row" data-m="${id}">${icon}<span><b>${title}</b><span class="sub">${sub}</span></span><span class="chev">›</span></button>`;
  renderers.more = function () {
    $("#more-root").innerHTML = `<div class="menu-list">
      ${row("sim", I.sim, "Probar estrategias", "Backtest con costos: cruce de medias, interferencia espectral, siempre largo")}
      ${row("results", I.res, "Resultados de la investigación", "Walk-forward, PBO, sesgo de supervivencia, costos y soles")}
      ${row("qaoa", I.q, "Laboratorio QAOA", "Circuito cuántico simulado vs. fuerza bruta clásica")}
      ${row("quantum", I.what, "¿Qué es cuántico de verdad?", "Física real, analogía y marketing")}
      ${row("theme", I.theme, "Tema claro / oscuro", "Cambia los colores de la app")}
      ${row("about", I.info, "Aviso de riesgo y acerca de", "Datos, licencias y limitaciones")}
    </div>`;
    $("#more-root").addEventListener("click", (e) => {
      const b = e.target.closest("[data-m]"); if (!b) return;
      const m = b.dataset.m;
      if (m === "sim") window.QL.go("sim");
      else if (["results", "qaoa", "quantum"].includes(m)) { window.QL.researchTab = m; window.QL.go("research"); if (window.QL.researchShow) window.QL.researchShow(m); }
      else if (m === "theme") $("#btn-theme").click();
      else if (m === "about") window.QL.showAbout();
    });
  };
})();
