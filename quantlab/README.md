# quantlab: laboratorio de estrategias "inspiradas en cuántica"

Aplicación en Python para **investigar** estrategias de trading, incluidas las
inspiradas en modelos de origen cuántico, con backtesting sin look-ahead,
costos, validación fuera de muestra y paper trading. No promete rentabilidad.

> ⚠️ **Advertencia de riesgo.** Es una herramienta educativa y de investigación.
> Los resultados de backtest son hipotéticos y no garantizan resultados futuros.
> Las criptomonedas pueden perder gran parte de su valor en poco tiempo (BTC
> cayó un 77 % entre 2021 y 2022 en estos datos). Las decisiones de inversión
> son tuyas. Quien escribió este código no es asesor financiero licenciado.
> Con montos importantes, consulta a un profesional regulado (en Perú, entidades
> supervisadas por la SMV).

**Resultado de la fase 1, en una línea:** la estrategia "cuántica" de
interferencia espectral pierde contra comprar y mantener y contra un cruce de
medias clásico, y la cartera con QAOA simulado no supera al benchmark. Detalles
en [`docs/resultados_fase1.md`](docs/resultados_fase1.md).

## Instalación

```bash
cd quantlab
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest                                               # 42 pruebas
```

Requiere Python ≥ 3.10 y acceso a `query1/query2.finance.yahoo.com` para
descargar datos. Sin red, usa `--synthetic`.

## Uso rápido

```bash
# Ejemplo completo (unos 90 s): BTC, ETH y universo de 8 criptos, reporte HTML
python scripts/run_example.py            # datos históricos reales (caché en data/cache/)
python scripts/run_example.py --synthetic
python scripts/run_example.py --refresh  # trae las velas más recientes

# CLI
quantlab download BTC-USD ETH-USD --start 2018-01-01
quantlab backtest --strategy spectral_interference --tickers BTC-USD \
                  --params '{"periods":[10,20,40],"memory":2}'
quantlab paper --strategy ma_cross --tickers BTC-USD    # una vela por ejecución
```

Desde Python:

```python
from quantlab.data import load_ohlcv, to_panel
from quantlab.backtest import BacktestConfig, run_backtest, buy_and_hold
from quantlab.strategies import SpectralInterference

prices = to_panel({"BTC-USD": load_ohlcv("BTC-USD", start="2018-01-01")})
cfg = BacktestConfig(initial_capital=10_000, commission_bps=10, slippage_bps=10)
res = run_backtest(prices, SpectralInterference().generate_signals(prices), cfg)
print(res.metrics(), buy_and_hold(prices, cfg).metrics())
```

## Estructura

```
quantlab/
├── src/quantlab/
│   ├── data/          descarga yfinance + caché Parquet/CSV, datos sintéticos etiquetados
│   ├── strategies/    interfaz Strategy, cruce de medias, interferencia espectral, cartera QAOA
│   ├── backtest/      motor vectorizado, métricas (Sharpe, DD, PSR, DSR), validación
│   ├── reports/       gráficos PNG y reporte HTML autocontenido
│   ├── paper/         paper trading (registro JSONL, estado JSON)
│   ├── execution/     salvaguarda: ejecución real DESACTIVADA y sin conector
│   └── cli.py
├── scripts/run_example.py
├── tests/             pruebas (look-ahead, costos, causalidad, QAOA, validación)
├── docs/              modelos_cuanticos.md, resultados_fase1.md
├── data/cache/        (no versionado)
└── reports/example/   reporte del ejemplo
```

## Cómo evita los errores clásicos

| Riesgo | Mitigación | Verificación |
|---|---|---|
| **Look-ahead bias** | La señal de la vela t se ejecuta en t+1 (`execution_lag ≥ 1`, lag 0 prohibido). La volatilidad usa solo el pasado. | `tests/test_engine.py`: shocks futuros no cambian el pasado; una señal "oráculo" solo gana si mira el futuro. `tests/test_strategies.py`: cada estrategia da la misma señal con datos truncados. |
| **Sobreajuste** | Selección solo en entrenamiento, walk-forward, grilla de robustez, Deflated Sharpe, exposición mínima para ser elegible. | `tests/test_validation.py` |
| **Sesgo de supervivencia** | **No mitigado:** Yahoo solo tiene monedas vivas. Se advierte en reportes y documentación. | — |
| **Costos** | Comisión + deslizamiento sobre la rotación, incluido el rebalanceo por drift. | `test_costs_are_charged_on_turnover` |
| **Comparación injusta** | Siempre contra comprar y mantener, y además contra "siempre largo + vol-target" (aísla el timing del tamaño de posición). | — |

## Configuración del motor (`BacktestConfig`)

| Parámetro | Default | Significado |
|---|---|---|
| `initial_capital` | 10,000 | USD simulados |
| `commission_bps` / `slippage_bps` | 10 / 10 | costo por lado sobre lo operado |
| `execution_lag` | 1 | velas entre señal y ejecución (mín. 1) |
| `sizing` | `vol_target` | `w = s · min(1, target_vol/σ)`; `none` usa la señal tal cual |
| `target_vol` | 0.40 | volatilidad anual objetivo por activo |
| `max_gross_leverage` | 1.0 | sin apalancamiento |
| `allow_short` | False | solo largo/fuera (lo habitual en cripto spot) |
| `rebalance_band` | 0.0 | >0 evita micro-rebalanceos (motor con bucle) |
| `periods_per_year` | 365 | cripto opera 24/7 |

## Paper trading y ejecución real

`quantlab paper` calcula la señal con la última vela cerrada y simula el llenado
al cierre ± deslizamiento. Escribe en `paper_trading/<nombre>_log.jsonl`, con
cada línea etiquetada `"mode": "PAPER (simulado, sin órdenes reales)"`, y guarda
el estado. Para correrlo a diario, prográmalo con cron o el Programador de tareas
después de las 19:00 de Lima (00:00 UTC).

La **ejecución real no existe** en este proyecto. `execution/live_guard.py` define
la barrera que un conector futuro debería cruzar: `QUANTLAB_ENABLE_LIVE=1`, una
frase de confirmación escrita con el monto máximo y, aun así,
`NotImplementedError`.

## Añadir una estrategia

```python
from dataclasses import dataclass
from typing import ClassVar
from quantlab.strategies.base import Strategy

@dataclass
class MyStrategy(Strategy):
    lookback: int = 50
    name: ClassVar[str] = "my_strategy"

    def generate_signals(self, prices):
        # La fila t solo puede usar prices.loc[:t]
        return (prices > prices.rolling(self.lookback).mean()).astype(float)
```

Agrégala a `tests/test_strategies.py::test_single_asset_strategies_are_causal`
antes de confiar en cualquier resultado.

## Pendiente (fases siguientes)

* Universo libre de sesgo de supervivencia (datos con monedas deslistadas).
* Modelo de costos por exchange (comisiones por nivel, spreads), conversión USD/PEN.
* Más pruebas estadísticas (bootstrap por bloques, Probability of Backtest Overfitting).
* Notebook interactivo y programación diaria del paper trading.
