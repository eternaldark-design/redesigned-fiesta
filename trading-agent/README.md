# trading-agent: CEREBRO (Opus) + REFLEJO (Jev), con riesgo en código

Agente de trading cripto 24/7. **Funciona en paper por defecto.** Este repo no incluye ningún adaptador de broker live, a propósito.

```
pip install pytest requests
python -m pytest -q                                  # 19 tests: causalidad, gates, Kelly, riesgo, loop, revisión
python ops/nightly_review.py journal/<fecha>.jsonl   # revisión nocturna
touch ops/KILL                                       # kill switch: bloquea toda orden
```

| Documento | Contenido |
|---|---|
| `docs/RESEARCH.md` | Régimen al 28-nov-2026 y finalistas (tesis, catalizadores, caso bajista, invalidación) con fuentes |
| `config/schemas/*.json` | Esquema Jev compilado por finalista |
| `docs/AGENKIT_PLAN.md` | Las 6 fases, con rutas y puertas |
| `docs/specs/SPEC.md` | Arquitectura e invariantes |

| Módulo | Responsabilidad |
|---|---|
| `agent/state_engine.py` | Libro L2 → snapshot causal de menos de 400 tokens (mid, spread, imbalance, RV, inventario, DD) |
| `agent/schema.py` | Esquema tipado. Ante cualquier salida inválida, falla cerrado |
| `agent/jev_client.py` | Adaptador HTTP de Jev. **Formato de la API sin verificar**, aislado en 2 funciones |
| `agent/policy.py` | Gates, calibrador y Kelly fraccional ≤ ¼ neto de costes |
| `agent/risk.py` | Kill switch, DD 15% con bloqueo, pérdida diaria, límites por símbolo y brutos, datos obsoletos |
| `agent/loop.py` | Bucle por vela, con journal JSONL |
| `agent/review.py` | Brier fuera de muestra, recalibración y puerta de promoción |

## ¿EN QUÉ PODRÍA ESTAR EQUIVOCADO?

1. **No hay edge demostrado.** Nada de esto prueba que Jev tenga poder predictivo sobre estos snapshots. Por eso el calibrador arranca en el punto de equilibrio: **el sistema no arriesga nada hasta que los datos fuera de muestra muestren un hit rate por encima de ese punto.** Si tras 30 días de paper el Brier calibrado no mejora el baseline, la conclusión correcta es apagarlo, no ajustar umbrales.
2. **¿Edge orgánico o de incentivos?** Los buybacks de HYPE son orgánicos (salen de comisiones), pero son **procíclicos**: en un mercado bajista caen justo cuando más falta harían. El fee switch de ENA es hoy un incentivo prometido, no un flujo real (el supply de USDe está lejos de $7.5B).
3. **¿Ya está descontado?** La subida de la Fed del 9-dic está descontada al ~91–99.8%. Los unlocks de diciembre salen en todos los calendarios públicos, así que el short por unlock es probablemente un trade crowded con funding en contra.
4. **¿El valor llega al token?** En HYPE sí. En ENA hoy no. BTC y ETH/BTC son trades de flujos, no de fundamentales. A PENDLE no se le puede asignar valor con cifras de ingresos que se contradicen en un factor 3.
5. **Costes y slippage.** El modelo asume 12 pb ida y vuelta con un stop de 150 pb. En altcoins de float bajo (cesta de unlocks), el slippage real puede multiplicar eso por 3–10 y anular el Kelly. Hay que medir el slippage realizado y reflejarlo en `cost_bps` antes de cualquier trade live.
6. **Etiquetado de la calibración.** "Objetivo antes del stop dentro del horizonte" es una aproximación. Si el horizonte no coincide con la estrategia real, la calibración miente.
7. **Datos secundarios.** La mayoría de cifras de la investigación vienen de medios y agregadores, y no pude consultar DefiLlama, CoinGlass ni Tokenomist directamente. Algunas fuentes son un único repositorio de GitHub. Varias cifras se contradicen y están marcadas `[SIN VERIFICAR]`.
8. **Herramientas sin verificar.** No pude confirmar que AgenKit exista. El formato de la API de Jev es una suposición basada en fuentes de terceros. Las cifras de latencia y coste de Jev las publica TypeSafe y nadie las ha reproducido de forma independiente.
9. **Límites duros en código: revisado.** Gates, tamaño, drawdown, pérdida diaria, kill switch y límites de posición están todos en `agent/policy.py`, `agent/risk.py` y `config/risk.json`. El modelo solo emite etiquetas y probabilidades. La escalación al CEREBRO pasa por una lista blanca (`hold`/`flatten`/`pause_symbol`) y el bucle nocturno no puede cambiar umbrales. Riesgo residual: el límite de posición se aplica al nocional de la orden, así que una posición puede superar el tope si el precio sube (no aumenta, pero tampoco se reduce sola). El siguiente paso es añadir una reducción automática.
10. **Riesgo operativo.** Riesgo de exchange o contraparte, caídas de la API, desincronización de reloj y un kill switch basado en un archivo local. Para live hace falta además un kill switch remoto y órdenes stop puestas en el exchange, no solo en memoria.

*No es asesoramiento financiero. Paper trading primero; dinero real solo con lo que puedas perder entero.*
