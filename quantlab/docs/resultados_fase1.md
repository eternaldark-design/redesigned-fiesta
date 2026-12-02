# Resultados de la fase 1: lectura honesta

> **Ilustrativo e hipotético.** Son backtests con datos históricos reales de
> Yahoo Finance (velas diarias, cierre 00:00 UTC), descargados el 2026-12-02.
> No garantizan resultados futuros y no son una recomendación de inversión.
> Capital de referencia: USD 10,000 simulados. Costos: 10 bps de comisión
> + 10 bps de deslizamiento por lado. Ejecución en la vela siguiente a la señal.
> Volatilidad objetivo: 40 % anual por activo, sin apalancamiento.

Reproducir: `python scripts/run_example.py`. Reporte completo:
`reports/example/report.html`. Números crudos: `reports/example/results.json`.

## Veredicto corto

**La estrategia "cuántica" de interferencia espectral no aporta nada: pierde
contra comprar y mantener y contra el baseline clásico en todas las pruebas.**
La cartera con QAOA simulado tampoco supera al benchmark, y QAOA nunca puede
superar a la fuerza bruta clásica, a la que iguala en el 93 % de los
rebalanceos. El único resultado algo prometedor es el baseline clásico (cruce
de medias), y aun así la evidencia es mixta.

## A. BTC-USD: entrenamiento / validación / prueba

Períodos: entrenamiento 2018-01-01 → 2022-06-16, validación 2022-06-17 → 2024-09-07,
prueba 2024-09-08 → 2026-12-02. Los parámetros se eligieron maximizando el Sharpe
en entrenamiento, solo entre combinaciones con al menos 10 % de exposición.

| Estrategia (período de **prueba**) | CAGR | Sharpe | Máx. drawdown | Costo anual |
|---|---:|---:|---:|---:|
| Comprar y mantener | 4.4 % | 0.32 | −53.1 % | 0.0 % |
| Siempre largo + vol-target | −0.4 % | 0.18 | −52.5 % | 0.8 % |
| Cruce de medias (10/50) | 14.5 % | 0.65 | −35.4 % | 2.2 % |
| **Interferencia espectral** (T = 20/40/80, m = 3) | **−34.1 %** | **−1.37** | **−64.1 %** | 2.9 % |

* **Espectral:** la mejor combinación elegible en *entrenamiento* ya tenía Sharpe
  negativo (−0.11). Ninguna de las 24 combinaciones superó el Sharpe de comprar
  y mantener (0.65 en entrenamiento + validación). El Sharpe mediano de la
  grilla fue −0.16 y el Deflated Sharpe 0.06: nada de esto es distinguible del
  ruido, y lo poco que se ve es negativo.
* **Cruce de medias:** ganó en la prueba con menos drawdown. Su DSR en
  entrenamiento fue 0.97 y las 8 combinaciones superaron al benchmark en
  entrenamiento + validación (Sharpe mediano 0.84), así que hay una "meseta" y
  no un pico aislado. Pero lee el walk-forward antes de entusiasmarte.

## Walk-forward (2 años para optimizar, 6 meses para operar, desde 2020-01-01)

| Estrategia | CAGR | Sharpe | Máx. drawdown | PSR |
|---|---:|---:|---:|---:|
| Comprar y mantener | 35.7 % | 0.82 | −76.6 % | 0.98 |
| Siempre largo + vol-target | 23.1 % | 0.71 | −65.1 % | — |
| Cruce de medias (re-optimizado) | 2.9 % | 0.25 | −55.3 % | 0.74 |
| Interferencia espectral (re-optimizada) | −11.1 % | −0.26 | −62.3 % | 0.24 |

Esta es la prueba más dura y la más realista, porque simula lo que uno haría en
la práctica: re-optimizar periódicamente. **Las dos estrategias activas pierden
claramente contra comprar y mantener.** El cruce de medias que se veía bien en
la separación fija se degrada al re-optimizar. Los parámetros "óptimos" de los
últimos 2 años no predicen los de los 6 meses siguientes. Para la espectral, los
periodos elegidos saltan de un tramo a otro (7/14/28 → 10/20/40 → 20/40/80 →
7/14/28...), que es la firma clásica de ajustar ruido.

## Prueba fuera de activo (parámetros de BTC aplicados a ETH, período de prueba)

| | CAGR | Sharpe |
|---|---:|---:|
| ETH comprar y mantener | −13.2 % | 0.13 |
| Cruce de medias | 9.4 % | 0.45 |
| Interferencia espectral | −25.0 % | −0.75 |

El cruce de medias limitó la caída en un período bajista, algo esperable en una
regla de tendencia que sale al mercado en las caídas largas. La espectral
volvió a perder.

## B. Cartera con QAOA simulado (8 criptos, elige 3, rebalanceo cada 30 días)

| Desde 2018-04 | CAGR | Sharpe | Máx. drawdown |
|---|---:|---:|---:|
| Igual peso comprar y mantener | 20.0 % | 0.64 | −89.8 % |
| BTC comprar y mantener | 28.1 % | 0.71 | −76.6 % |
| Cartera fuerza bruta (óptimo exacto) | 5.3 % | 0.32 | −56.2 % |
| Cartera QAOA simulado | 4.2 % | 0.29 | −56.7 % |

* QAOA encontró el mismo óptimo que la fuerza bruta en **93 % de 106
  rebalanceos**. Cuando no lo encontró, el resultado fue algo peor. **Es
  imposible que sea mejor**: la fuerza bruta es exacta.
* La probabilidad media de medir el óptimo en un disparo fue 1.1 %, frente a
  0.4 % al azar. QAOA hace lo que promete como algoritmo, pero eso no se
  traduce en dinero porque el objetivo depende de μ estimado con 90 días, que
  es casi puro ruido.
* La cartera reduce el drawdown (−56 % frente a −90 %) porque pasó el 40 % de
  los rebalanceos en efectivo, pero pierde mucho retorno. Una reducción de
  riesgo parecida se consigue simplemente con menos exposición.
* En el período de prueba: igual peso −13.4 % de CAGR, fuerza bruta −18.6 % y
  QAOA −19.0 %.

## Sesgos y limitaciones que siguen presentes

1. **Sesgo de supervivencia (grave en cripto):** el universo (BTC, ETH, XRP, LTC,
   BCH, ADA, XLM, DOGE) se eligió en 2026 entre monedas que sobrevivieron.
   LUNA, FTT y cientos más no están. Eso infla los benchmarks de "comprar y
   mantener" del universo.
2. **El período de prueba ya no es virgen.** Después de la primera corrida
   corregí dos cosas: (a) la normalización de la señal espectral estaba mal
   escalada, y (b) la selección por Sharpe elegía configuraciones que casi
   nunca operaban, así que añadí el requisito de 10 % de exposición. Las dos se
   detectaron en *entrenamiento*, pero yo ya había visto la prueba. La
   conclusión negativa no cambió con las correcciones.
3. **Pruebas múltiples:** se probaron 8 + 24 combinaciones y 3 familias de
   estrategias. Hay que mirar el DSR y el walk-forward, no el mejor número.
4. **Modelo de costos simple:** costo proporcional fijo. No modela comisiones
   mínimas, spreads variables en crisis ni el impacto de mercado. Tampoco el
   costo de financiamiento (no hay apalancamiento ni cortos por defecto).
5. **"n_trades"** cuenta cada ajuste de posición (incluidos los rebalanceos
   diarios por volatilidad), no los viajes de ida y vuelta.
6. **Datos de Yahoo:** gratuitos, no oficiales y con posibles errores o
   revisiones. Tampoco hay ajuste por impuestos (en Perú, las ganancias de
   capital por cripto pueden estar gravadas: consúltalo con un contador).
7. **Vela diaria a las 00:00 UTC** (19:00 en Lima): suponer la ejecución en ese
   instante exacto es una idealización.

## Qué haría falta para tomarse en serio cualquiera de estas estrategias

* Superar a comprar y mantener **en walk-forward**, con PSR > 0.95, en varios
  activos y con los costos de un exchange concreto.
* Varios meses de paper trading cuyos resultados sean coherentes con el backtest.
* Aun así, recordar que la decisión de invertir es tuya. Con montos
  importantes, consulta a un profesional regulado.
