# Resultados de la fase 2: lectura honesta

> **Ilustrativo e hipotético.** Backtests con datos históricos reales de Yahoo
> Finance (velas diarias, cierre 00:00 UTC, descargados el 2026-12-02) y USD/PEN
> de `PEN=X`. No garantizan resultados futuros y no son una recomendación.
> Capital de referencia: USD 10,000 simulados.
> **No se re-optimizó nada:** se usan los parámetros elegidos en el
> entrenamiento de la fase 1 (cruce 10/50; espectral T = 20/40/80, m = 3).

Reproducir: `python scripts/run_phase2.py` (unos 5 minutos). Reporte:
`reports/phase2/report.html`. Cifras crudas: `reports/phase2/results.json`.

## Veredicto corto

1. **El sesgo de supervivencia era enorme.** La cartera de igual peso con las
   monedas que sobreviven hoy rinde 19.7 % anual. Con el top 20 real de enero de
   2018 rinde **8.5 %**, unos 11 puntos al año de ilusión. 14 de esas 18 monedas
   perdieron más del 60 %, y 8 perdieron más del 95 %.
2. **La estrategia "cuántica" de interferencia espectral sigue perdiendo**, y
   ahora con significancia estadística: su IC del 95 % para la diferencia de
   Sharpe frente a comprar y mantener es [−1.71, −0.42], completamente negativo.
   Su PBO es 0.87: elegir su "mejor" configuración es peor que elegir al azar.
3. **El cruce de medias tampoco supera al benchmark en walk-forward** (p = 0.96
   de no superarlo) y tiene PBO = 0.52: su "meseta" de la fase 1 no se sostiene.
4. **La cartera con QAOA simulado** supera a la de igual peso del universo
   honesto, pero **no de forma significativa** (p = 0.28). Además salió algo
   mejor que la fuerza bruta exacta por una razón que no pude aislar (ver §4).
   Ninguna cartera supera a mantener solo BTC (28 % anual), que es en sí mismo
   una elección hecha con información de hoy.

## 1. Costos realistas (BTC-USD, parámetros fijos)

| Preset (supuesto) | Comprar y mantener | Cruce 10/50 | Espectral | Costo anual del cruce |
|---|---:|---:|---:|---:|
| `flat_phase1` (10 + 10 bps) | 18.0 % | 25.4 % | −11.9 % | 1.9 % |
| `global_exchange_taker` (10 bps + spread 1–5 bps + vol.) | 18.0 % | 25.6 % | −11.8 % | 1.8 % |
| `local_broker_retail` (50 + 50 bps, mínimo USD 1) | 18.0 % | 14.4 % | −24.9 % | **11.1 %** |

CAGR de 2018 a hoy, que **incluye el período de entrenamiento** del cruce (por eso
se ve tan bien). En la prueba (2024-09 →) con el bróker minorista, el cruce cae de
14.9 % a 3.6 % anual.

**Lección práctica:** con una app o bróker que cobra un spread de ~1 %, una
estrategia que rebalancea a diario pierde más del 10 % anual solo en costos.
Comprar y mantener casi no paga costos. Si vas a operar, el exchange importa
más que la estrategia. Los presets son supuestos: verifica las tarifas reales.

## 2. Walk-forward con costos `global_exchange_taker` + bootstrap (desde 2020-01-01)

| | CAGR | Sharpe | Δ Sharpe vs. comprar y mantener [IC 95 %] | P(no supera) |
|---|---:|---:|---|---:|
| Comprar y mantener | 35.7 % | 0.82 | — | — |
| Siempre largo + vol-target | 23.1 % | 0.71 | −0.11 [−0.37, +0.13] | 0.83 |
| Cruce de medias (re-optimizado) | 3.0 % | 0.25 | −0.56 [−1.21, +0.08] | 0.96 |
| Interferencia espectral (re-optimizada) | −10.7 % | −0.25 | **−1.07 [−1.71, −0.42]** | **1.00** |

Bootstrap estacionario por bloques (media de 20 días, 2,000 réplicas). Ojo: el
IC del Sharpe de **comprar y mantener** también es amplio, [0.03, 1.64]. Con 7
años de datos de cripto casi nada se puede afirmar con precisión.

**PBO (CSCV, 924 particiones):** cruce de medias 0.52, espectral **0.87**.

## 3. En soles (inversor que fondea en PEN)

USD/PEN subió 9.5 % en el período: el sol se depreció y eso **ayudó** al
inversor peruano. Con 0.5 % de spread cambiario en la entrada y la salida
(supuesto):

| | CAGR en USD | CAGR en PEN | S/ inicial → final |
|---|---:|---:|---:|
| Comprar y mantener BTC | 18.0 % | 19.2 % | 31,677 → 149,810 |
| Cruce 10/50 (incluye período de entrenamiento) | 25.6 % | 26.8 % | 31,677 → 261,759 |

Ese efecto cambiario no se repite por diseño: si el sol se aprecia, juega en
contra. Tampoco hay impuestos en estos números: las ganancias de capital con
cripto pueden estar gravadas en Perú (consúltalo con un contador). El tipo de
cambio inicial de Yahoo (3.168) parece algo bajo frente a otras fuentes de enero
de 2018; verifícalo con el BCRP si necesitas precisión.

## 4. Sesgo de supervivencia y cartera QAOA en el universo honesto

Universo point-in-time: 18 monedas del top 20 de enero de 2018 (faltan IOTA y
NANO por falta de datos en Yahoo; ambas cayeron más de 90 %, así que el sesgo
residual favorece a los benchmarks). Filtro de liquidez causal: top 10 por
volumen en USD. Desde 2018-04-01:

| | CAGR | Sharpe | Máx. DD |
|---|---:|---:|---:|
| Igual peso, supervivientes de hoy (fase 1) | 19.7 % | 0.63 | −89 % |
| **Igual peso, top 20 de 2018** | **8.5 %** | 0.47 | −88 % |
| BTC comprar y mantener | 28.0 % | 0.71 | −77 % |
| Cartera fuerza bruta (supervivientes, fase 1) | 4.9 % | 0.31 | −57 % |
| Cartera fuerza bruta (point-in-time) | 11.5 % | 0.51 | −49 % |
| Cartera QAOA simulado (point-in-time, semilla 0) | 16.9 % | 0.67 | −47 % |
| Control: selección **al azar** (30 semillas), mediana [p10, p90] | 8.2 % [1.6 %, 13.2 %] | 0.42 | — |

Resultado por semilla del optimizador (5 semillas):

| | CAGR (rango) |
|---|---|
| QAOA simulado | 12.5 % – 16.9 % |
| Control clásico "al azar entre las 5 mejores carteras" | 9.6 % – 12.3 % |
| Fuerza bruta (óptimo exacto) | 11.5 % |

Lectura honesta:

* **El optimizador exacto apenas supera al azar.** La fuerza bruta queda en el
  percentil 73 de las 30 selecciones aleatorias, que es compatible con suerte.
* **QAOA superó a la fuerza bruta en las 5 semillas, y también al control
  clásico top-5.** Mi hipótesis previa (una optimización imperfecta sobreajusta
  menos al μ ruidoso) **no quedó confirmada** por ese control. No sé por qué
  QAOA elige carteras algo mejores, y no lo voy a adornar. Hay que tener en
  cuenta tres cosas:
  - Corre en una CPU clásica: cualquier ventaja es de la **heurística** (cómo
    reparte la probabilidad entre soluciones casi óptimas), no de un efecto
    físico cuántico.
  - Frente a la cartera de igual peso, la diferencia de Sharpe **no es
    significativa** (p = 0.28 para la mejor semilla; IC [−0.39, +0.79]).
  - Probé varios controles después de ver el resultado (comparaciones
    múltiples), y es un único camino histórico.
* **Mejoró frente a la fase 1**, pero el universo cambió, así que no es una
  comparación limpia: la cartera de fuerza bruta pasa de 4.9 % (supervivientes)
  a 11.5 % (point-in-time). El filtro de liquidez y la regla de "ir a efectivo"
  evitaron gran parte de las monedas que colapsaron. Eso sugiere que lo útil es
  la regla de momentum/efectivo, no el optimizador. No lo probé por separado.

**Siguiente prueba necesaria** para tomarse en serio el resultado de QAOA:
repetirlo en otro universo point-in-time (por ejemplo, el top 20 de enero de 2020)
sin cambiar nada, y con más semillas. Si la ventaja sobre la fuerza bruta
desaparece, era ruido.

## Cambios de ingeniería en esta fase

* **Bug corregido en el paper trader** (lo detectó la nueva prueba paper vs.
  backtest): en las ventas, el deslizamiento inflaba la cantidad vendida y dejaba
  un corto residual. Ahora el paper reproduce al backtest con una diferencia
  < 0.01 % en las pruebas.
* La comisión mínima se aplica solo a la comisión, no al spread (antes el motor
  y el paper lo hacían distinto).
* La comprobación de "máximo 14 activos" para QAOA ahora se hace por rebalanceo
  (activos elegibles), no sobre el panel completo.

## Limitaciones que siguen presentes

1. Sesgo residual de supervivencia (IOTA, NANO) y la reconstrucción de memoria
   del top 20 de 2018. Verifícala con una instantánea histórica.
2. Los presets de costos son supuestos ilustrativos.
3. El período de prueba de la fase 1 ya fue observado varias veces.
4. Sin impuestos ni costos de retiro o depósito, salvo el spread cambiario supuesto.
5. Un solo camino histórico: el bootstrap ayuda, pero no crea historia nueva.

Las decisiones de inversión son tuyas. Con montos importantes, consulta a un
profesional regulado.
