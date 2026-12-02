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

**Resultados en una línea:**

* **Fase 1:** la estrategia "cuántica" de interferencia espectral pierde contra
  comprar y mantener y contra un cruce de medias clásico
  ([`docs/resultados_fase1.md`](docs/resultados_fase1.md)).
* **Fase 2:** con costos realistas, un universo sin sesgo de supervivencia y
  pruebas estadísticas, la espectral pierde de forma significativa (PBO 0.87).
  El sesgo de supervivencia inflaba unos 11 puntos anuales al benchmark. Ninguna
  estrategia supera a su benchmark con significancia
  ([`docs/resultados_fase2.md`](docs/resultados_fase2.md)).

## App Android (APK)

`android/dist/quantlab-0.5.0.apk` es una app offline (sin permiso de Internet) con el aspecto de una
plataforma de gráficos financieros: lista de seguimiento, gráfico a pantalla completa con indicadores,
tipos de gráfico y explicación de cada vela, 9 clases para principiantes con prácticas sobre las mismas
velas, práctica vela a vela con el futuro oculto, simulador de estrategias, laboratorio QAOA y los
resultados de las fases 1 y 2. Instalación y compilación en [`android/README.md`](android/README.md).

## Instalación

```bash
cd quantlab
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest                                               # 65 pruebas
```

Requiere Python ≥ 3.10 y acceso a `query1/query2.finance.yahoo.com` para
descargar datos. Sin red, usa `--synthetic`.

## Uso rápido

```bash
# Ejemplo completo (unos 90 s): BTC, ETH y universo de 8 criptos, reporte HTML
python scripts/run_example.py            # datos históricos reales (caché en data/cache/)
python scripts/run_example.py --synthetic
python scripts/run_example.py --refresh  # trae las velas más recientes

# Fase 2: costos por exchange, universo point-in-time, soles, bootstrap y PBO (~5 min)
python scripts/run_phase2.py

# Paper trading diario de varias carteras (+ seguimiento paper vs. backtest)
python scripts/paper_daily.py --portfolios paper_portfolios.example.json
python scripts/paper_daily.py --portfolios paper_portfolios.example.json --backfill 60   # simular 60 días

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
│   ├── data/          yfinance + caché, sintéticos, universo point-in-time, deslistado, USD/PEN
│   ├── strategies/    interfaz Strategy, cruce de medias, interferencia espectral, cartera QAOA
│   ├── backtest/      motor, costos por exchange, métricas (PSR, DSR), validación, bootstrap, PBO
│   ├── reports/       gráficos PNG y reporte HTML autocontenido
│   ├── paper/         paper trading (JSONL/JSON), carteras en JSON, seguimiento vs. backtest
│   ├── execution/     salvaguarda: ejecución real DESACTIVADA y sin conector
│   └── cli.py
├── scripts/           run_example.py (fase 1), run_phase2.py, paper_daily.py
├── tests/             pruebas (look-ahead, costos, causalidad, QAOA, validación)
├── docs/              modelos_cuanticos.md, resultados_fase1.md, resultados_fase2.md
├── data/cache/        (no versionado)
├── paper_portfolios.example.json
└── reports/           example/ (fase 1), phase2/
```

## Cómo evita los errores clásicos

| Riesgo | Mitigación | Verificación |
|---|---|---|
| **Look-ahead bias** | La señal de la vela t se ejecuta en t+1 (`execution_lag ≥ 1`, lag 0 prohibido). La volatilidad usa solo el pasado. | `tests/test_engine.py`: shocks futuros no cambian el pasado; una señal "oráculo" solo gana si mira el futuro. `tests/test_strategies.py`: cada estrategia da la misma señal con datos truncados. |
| **Sobreajuste** | Selección solo en entrenamiento, walk-forward, grilla de robustez, Deflated Sharpe, exposición mínima para ser elegible. | `tests/test_validation.py` |
| **Sesgo de supervivencia** | Universo point-in-time (top 20 de enero de 2018), filtro de liquidez causal y pérdida explícita al dejar de cotizar. Residual: IOTA y NANO no tienen datos. | `tests/test_universe_fx.py` |
| **Costos** | Comisión + medio spread por activo + deslizamiento según la volatilidad pasada + comisión mínima en USD (presets editables). | `tests/test_costs.py` |
| **Suerte estadística** | Bootstrap estacionario por bloques de la diferencia de Sharpe; PBO por CSCV; controles con selección aleatoria. | `tests/test_stats.py` |
| **Paper ≠ backtest** | El paper trading, vela a vela, debe reproducir al backtest (< 0.1 %). | `tests/test_paper_tracking.py` |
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
| `cost_model` | None | preset (`flat_phase1`, `global_exchange_taker`, `local_broker_retail`) o un `CostModel`; reemplaza a commission/slippage |

## Paper trading y ejecución real

`scripts/paper_daily.py` (o `quantlab paper` para una sola cartera) calcula la
señal con la última vela cerrada y simula el llenado al cierre ± deslizamiento,
con el modelo de costos de cada cartera. Es idempotente (no repite una vela) y
genera `paper_trading/tracking.json` con la divergencia paper vs. backtest. Las
instrucciones de cron y del Programador de tareas de Windows están en la
cabecera del script. Escribe en `paper_trading/<nombre>_log.jsonl`, con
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

## Pendiente (fase 3)

* Repetir la cartera en otro universo point-in-time (por ejemplo, el top 20 de 2020)
  sin cambiar nada, para ver si el resultado de QAOA era ruido.
* Separar el aporte de la regla de momentum/efectivo del aporte del optimizador.
* Verificar el top 20 de 2018 con una instantánea histórica y las tarifas reales de tu exchange.
* Impuestos (Perú) y costos de depósito y retiro; notebook interactivo.
