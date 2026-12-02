"""Reportes: curva de capital, drawdown y tabla de métricas, en PNG y en un HTML autocontenido."""

from __future__ import annotations

import base64
import html
import io
from datetime import datetime, timezone
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from quantlab.backtest.metrics import drawdown_series  # noqa: E402

# Paleta categórica en orden fijo (validada para daltonismo); el benchmark va en gris neutro.
SERIES_COLORS = ["#257de0", "#f47230", "#00b894", "#6a4ce2", "#ee7fac", "#008a17", "#f2a600", "#ec4647"]
BENCH_COLOR = "#666666"
TEXT = "#191919"
GRID = "#e6e6e6"

DISCLAIMER = (
    "Resultados de backtest con datos históricos o simulados. Son ilustrativos e hipotéticos: "
    "no garantizan resultados futuros y no constituyen asesoría financiera. Las decisiones de "
    "inversión son del usuario; con montos importantes conviene consultar a un profesional regulado."
)

PCT_COLS = {"cost_drag_annual", "total_return", "cagr", "ann_vol", "max_drawdown", "exposure_time", "excess_cagr", "mdd_diff"}


def _style(ax):
    ax.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#bbbbbb")
    ax.tick_params(colors="#666666", labelsize=9)


BENCH_STYLES = [("#555555", "--"), ("#8a8a8a", ":"), ("#555555", "-.")]


def _color_map(names: list[str], benchmarks: set[str]) -> dict[str, tuple[str, str]]:
    """Estrategias: paleta categórica en orden fijo. Benchmarks: grises con trazos distintos."""
    out, i, j = {}, 0, 0
    for n in names:
        if n in benchmarks:
            out[n] = BENCH_STYLES[j % len(BENCH_STYLES)]
            j += 1
        else:
            out[n] = (SERIES_COLORS[i % len(SERIES_COLORS)], "-")
            i += 1
    return out


def plot_equity(equities: dict[str, pd.Series], benchmarks: set[str] = frozenset(), title: str = "", log: bool = True):
    fig, ax = plt.subplots(figsize=(10, 4.8), dpi=110)
    colors = _color_map(list(equities), set(benchmarks))
    for name, eq in equities.items():
        c, ls = colors[name]
        ax.plot(eq.index, eq.values, color=c, linestyle=ls, linewidth=1.8 if name not in benchmarks else 1.4, label=name)
    if log:
        ax.set_yscale("log")
    ax.set_ylabel("Capital (USD, escala log)" if log else "Capital (USD)", color=TEXT)
    ax.set_title(title or "Curva de capital (neta de costos)", color=TEXT, loc="left", fontsize=12)
    _style(ax)
    ax.legend(frameon=False, fontsize=9, loc="upper left")
    fig.tight_layout()
    return fig


def plot_drawdown(equities: dict[str, pd.Series], benchmarks: set[str] = frozenset(), title: str = ""):
    fig, ax = plt.subplots(figsize=(10, 3.6), dpi=110)
    colors = _color_map(list(equities), set(benchmarks))
    for name, eq in equities.items():
        c, ls = colors[name]
        dd = drawdown_series(eq) * 100
        ax.plot(dd.index, dd.values, color=c, linestyle=ls, linewidth=1.4, label=name)
    ax.set_ylabel("Caída desde máximo (%)", color=TEXT)
    ax.set_title(title or "Drawdown", color=TEXT, loc="left", fontsize=12)
    _style(ax)
    ax.legend(frameon=False, fontsize=9, loc="lower left")
    fig.tight_layout()
    return fig


def plot_heatmap(table: pd.DataFrame, x: str, y: str, value: str = "sharpe", title: str = ""):
    """Mapa de calor de una grilla 2D de parámetros (rampa secuencial azul de un solo tono)."""
    pivot = table.pivot_table(index=y, columns=x, values=value, aggfunc="mean")
    fig, ax = plt.subplots(figsize=(6.5, 4.2), dpi=110)
    im = ax.imshow(pivot.values, cmap="Blues", aspect="auto", origin="lower")
    ax.set_xticks(range(len(pivot.columns)), [str(c) for c in pivot.columns])
    ax.set_yticks(range(len(pivot.index)), [str(i) for i in pivot.index])
    ax.set_xlabel(x)
    ax.set_ylabel(y)
    for i in range(pivot.shape[0]):
        for j in range(pivot.shape[1]):
            v = pivot.values[i, j]
            if pd.notna(v):
                norm = (v - pd.Series(pivot.values.ravel()).min()) / (
                    (pd.Series(pivot.values.ravel()).max() - pd.Series(pivot.values.ravel()).min()) or 1
                )
                ax.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=8,
                        color="white" if norm > 0.6 else TEXT)
    ax.set_title(title or f"{value} por combinación de parámetros", loc="left", fontsize=11, color=TEXT)
    fig.colorbar(im, ax=ax, shrink=0.8, label=value)
    fig.tight_layout()
    return fig


def fig_to_base64(fig) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode()


def save_fig(fig, path: Path) -> str:
    """Guarda el PNG en disco y devuelve su base64 para incrustarlo en el HTML."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, bbox_inches="tight")
    return fig_to_base64(fig)


def format_metrics_table(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for col in out.columns:
        if col in PCT_COLS:
            out[col] = out[col].map(lambda v: f"{v:.1%}" if pd.notna(v) else "")
        elif pd.api.types.is_float_dtype(out[col]):
            out[col] = out[col].map(lambda v: f"{v:.2f}" if pd.notna(v) else "")
    return out


class HtmlReport:
    """Constructor mínimo de un reporte HTML autocontenido (imágenes en base64)."""

    def __init__(self, title: str, data_source: str):
        self.title = title
        self.data_source = data_source
        self.parts: list[str] = []

    def heading(self, text: str, level: int = 2):
        self.parts.append(f"<h{level}>{html.escape(text)}</h{level}>")

    def paragraph(self, text: str, raw: bool = False):
        self.parts.append(f"<p>{text if raw else html.escape(text)}</p>")

    def note(self, text: str):
        self.parts.append(f'<div class="note">{html.escape(text)}</div>')

    def image(self, b64: str, alt: str):
        self.parts.append(f'<img alt="{html.escape(alt)}" src="data:image/png;base64,{b64}">')

    def table(self, df: pd.DataFrame, caption: str = "", index: bool = True):
        cap = f"<caption>{html.escape(caption)}</caption>" if caption else ""
        tbl = format_metrics_table(df).to_html(index=index, border=0, classes="metrics", escape=True)
        self.parts.append(f'<div class="tablewrap">{tbl.replace("<thead>", cap + "<thead>", 1)}</div>')

    def save(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        body = "\n".join(self.parts)
        doc = f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(self.title)}</title>
<style>
:root {{ --bg:#ffffff; --text:#191919; --muted:#666666; --line:#e6e6e6; --warn-bg:#fff6e5; --warn:#8a5a00; }}
@media (prefers-color-scheme: dark) {{ :root {{ --bg:#191919; --text:#efefef; --muted:#9c9c9c; --line:#333; --warn-bg:#2b2416; --warn:#f2c46b; }} img {{ background:#fff; }} }}
body {{ background:var(--bg); color:var(--text); font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;
       max-width:1100px; margin:0 auto; padding:16px; line-height:1.5; }}
h1 {{ font-size:1.6rem; margin-bottom:0.2rem; }} h2 {{ margin-top:2rem; border-bottom:1px solid var(--line); }}
.meta {{ color:var(--muted); font-size:0.9rem; }}
.note, .disclaimer {{ background:var(--warn-bg); color:var(--warn); padding:10px 14px; border-radius:6px; margin:12px 0; }}
img {{ max-width:100%; height:auto; border-radius:4px; }}
.tablewrap {{ overflow-x:auto; }}
table.metrics {{ border-collapse:collapse; font-size:0.88rem; font-variant-numeric:tabular-nums; }}
table.metrics th, table.metrics td {{ padding:4px 10px; border-bottom:1px solid var(--line); text-align:right; }}
table.metrics th:first-child, table.metrics td:first-child {{ text-align:left; }}
caption {{ text-align:left; color:var(--muted); padding:4px 0; }}
</style></head><body>
<h1>{html.escape(self.title)}</h1>
<p class="meta">Generado: {now} · Fuente de datos: {html.escape(self.data_source)}</p>
<div class="disclaimer">{html.escape(DISCLAIMER)}</div>
{body}
</body></html>"""
        path.write_text(doc, encoding="utf-8")
        return path
