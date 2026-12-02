"""Descarga de datos OHLCV históricos con caché local (Parquet o CSV).

Fuente: Yahoo Finance vía `yfinance` (gratuita, no oficial, sin garantías de
calidad). Notas importantes sobre los datos:

* Los datos de Yahoo pueden tener huecos, velas erróneas o revisiones. Hay que
  revisarlos antes de confiar en un resultado.
* Para cripto, la vela diaria cierra a las 00:00 UTC.
* Solo existen activos que siguen listados hoy: **sesgo de supervivencia**.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from quantlab.config import CACHE_DIR

logger = logging.getLogger(__name__)

OHLCV_COLUMNS = ["open", "high", "low", "close", "volume"]


def clean_ohlcv(df: pd.DataFrame) -> pd.DataFrame:
    """Normaliza un DataFrame OHLCV.

    Pasa las columnas a minúsculas, deja el índice como fecha sin zona horaria,
    ordena, quita duplicados y elimina filas con cierre ausente o no positivo.
    """
    if df.empty:
        return pd.DataFrame(columns=OHLCV_COLUMNS, index=pd.DatetimeIndex([], name="date"))
    out = df.copy()
    out.columns = [str(c).lower().replace(" ", "_") for c in out.columns]
    missing = [c for c in OHLCV_COLUMNS if c not in out.columns]
    if missing:
        raise ValueError(f"Faltan columnas OHLCV: {missing}")
    out = out[OHLCV_COLUMNS]
    idx = pd.DatetimeIndex(out.index)
    if idx.tz is not None:
        idx = idx.tz_convert("UTC").tz_localize(None)
    out.index = idx.normalize()
    out.index.name = "date"
    out = out[~out.index.duplicated(keep="last")].sort_index()
    out = out.apply(pd.to_numeric, errors="coerce")
    out = out[out["close"].notna() & (out["close"] > 0)]
    return out


def _cache_paths(ticker: str, interval: str, cache_dir: Path, fmt: str) -> tuple[Path, Path]:
    safe = ticker.replace("/", "_").replace("^", "IDX_").replace("=", "_")
    base = cache_dir / f"{safe}_{interval}"
    return base.with_suffix(f".{fmt}"), base.with_suffix(".meta.json")


def _download_yfinance(ticker: str, start: str, end: str | None, interval: str) -> pd.DataFrame:
    import yfinance as yf  # import diferido: los tests no necesitan red

    raw = yf.Ticker(ticker).history(start=start, end=end, interval=interval, auto_adjust=True)
    if raw is None or raw.empty:
        raise RuntimeError(
            f"yfinance no devolvió datos para {ticker}. ¿Hay conexión a query1/query2.finance.yahoo.com?"
        )
    return clean_ohlcv(raw)


def _write(df: pd.DataFrame, path: Path, fmt: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "parquet":
        df.to_parquet(path)
    else:
        df.to_csv(path)


def _read(path: Path, fmt: str) -> pd.DataFrame:
    if fmt == "parquet":
        return pd.read_parquet(path)
    return pd.read_csv(path, index_col=0, parse_dates=True)


def load_ohlcv(
    ticker: str,
    start: str = "2018-01-01",
    end: str | None = None,
    interval: str = "1d",
    cache_dir: Path | str | None = None,
    refresh: bool = False,
    fmt: str = "parquet",
) -> pd.DataFrame:
    """Carga OHLCV de un ticker, usando la caché local si cubre el rango pedido.

    Política de caché (simple y explícita):

    * Si no existe caché, o ``refresh=True``, se descarga y se guarda.
    * Si existe caché y su fecha de inicio solicitada es <= ``start`` (y, si se
      pasa ``end``, su fin descargado es >= ``end``), se usa la caché.
    * Con ``end=None`` la caché NO se actualiza sola: usa ``refresh=True`` para
      traer las velas nuevas (así los resultados son reproducibles).

    El ``end`` es exclusivo, como en yfinance.
    """
    if fmt not in ("parquet", "csv"):
        raise ValueError("fmt debe ser 'parquet' o 'csv'")
    cache_dir = Path(cache_dir) if cache_dir is not None else CACHE_DIR
    data_path, meta_path = _cache_paths(ticker, interval, cache_dir, fmt)

    use_cache = False
    if data_path.exists() and meta_path.exists() and not refresh:
        meta = json.loads(meta_path.read_text())
        starts_ok = pd.Timestamp(meta["start"]) <= pd.Timestamp(start)
        ends_ok = end is None or (meta.get("end") is None or pd.Timestamp(meta["end"]) >= pd.Timestamp(end))
        use_cache = starts_ok and ends_ok

    if use_cache:
        df = _read(data_path, fmt)
        logger.info("Caché usada para %s (%s filas, hasta %s)", ticker, len(df), df.index.max())
    else:
        logger.info("Descargando %s desde Yahoo Finance...", ticker)
        df = _download_yfinance(ticker, start, end, interval)
        _write(df, data_path, fmt)
        meta = {
            "ticker": ticker,
            "interval": interval,
            "start": start,
            "end": end,
            "source": "Yahoo Finance via yfinance (auto_adjust=True)",
            "downloaded_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "rows": int(len(df)),
        }
        meta_path.write_text(json.dumps(meta, indent=2))

    df = df.loc[pd.Timestamp(start):]
    if end is not None:
        df = df.loc[: pd.Timestamp(end) - pd.Timedelta(days=1)]
    df.attrs["source"] = f"HISTÓRICO REAL: Yahoo Finance ({ticker}, {interval})"
    return df


def load_universe(tickers: list[str], **kwargs) -> dict[str, pd.DataFrame]:
    """Carga varios tickers. Los que fallan se informan y se omiten."""
    out: dict[str, pd.DataFrame] = {}
    for t in tickers:
        try:
            out[t] = load_ohlcv(t, **kwargs)
        except Exception as exc:  # noqa: BLE001 - informamos y seguimos
            logger.warning("No se pudo cargar %s: %s", t, exc)
    return out


def to_panel(data: dict[str, pd.DataFrame], field: str = "close") -> pd.DataFrame:
    """Une varios OHLCV en un panel ancho (fechas x tickers) para un campo dado.

    Se usa unión externa de fechas. Un activo que aún no existía queda como NaN,
    y el motor de backtest le asigna peso 0.
    """
    panel = pd.concat({t: df[field] for t, df in data.items()}, axis=1).sort_index()
    panel.index.name = "date"
    sources = {df.attrs.get("source", "desconocida") for df in data.values()}
    panel.attrs["source"] = "; ".join(sorted(sources))
    return panel
