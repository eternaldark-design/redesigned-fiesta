# Plan de construcción en 6 fases con puertas de aprobación

> **Sobre AgenKit.** No pude verificar `agenkit.xyz`: la búsqueda web no devolvió nada sobre ese dominio y el proxy del entorno bloquea el host. **No instalé software sin verificar** en el entorno. El plan es agnóstico de la herramienta: cada fase deja artefactos en rutas fijas y tiene una puerta que aprueba un humano (un archivo en `ops/`). Si AgenKit existe y hace lo que se describe, puede apuntarse a `docs/specs/SPEC.md` y seguir estas mismas fases.

| # | Fase | Artefactos (rutas exactas) | Puerta (la aprueba el operador) |
|---|---|---|---|
| 1 | **Especificación** | `docs/specs/SPEC.md`, `docs/RESEARCH.md`, `config/risk.json` | `ops/GATE_1_SPEC` existe; los datos `PENDIENTE` de RESEARCH.md están rellenados con fuentes primarias |
| 2 | **Arquitectura** | `docs/specs/SPEC.md` §Arquitectura; interfaces en `agent/jev_client.py` (`DecisionModel`) y `agent/execution.py` (`Broker`) | `ops/GATE_2_ARCH`; el formato de la API de Jev, verificado contra la documentación oficial (solo cambian `_to_request` y `_from_response`) |
| 3 | **Plan** | este archivo + issues por módulo | `ops/GATE_3_PLAN` |
| 4 | **Construcción test-first** | `agent/state_engine.py`, `agent/schema.py`, `agent/policy.py`, `agent/risk.py`, `agent/execution.py`, `agent/escalation.py`, `agent/loop.py`, `agent/review.py`, `tests/test_core.py`, `config/schemas/*.json` | `pytest` en verde; los tests de riesgo y causalidad son obligatorios |
| 5 | **Revisión** | backtest con datos L2 reales (`data/` + `agent/state_engine.replay`), salida de `ops/nightly_review.py`, revisión de código | `ops/GATE_5_REVIEW`; Brier calibrado mejor que el baseline en fuera de muestra con al menos 200 llamadas; PnL neto de costes > 0 en 30 días de paper |
| 6 | **Envío** | despliegue en paper → micro-live | Paper: `TRADING_MODE=paper`. Live: `ops/LIVE_APPROVED` + `TRADING_MODE=live` + un adaptador de broker live revisado (este repo no incluye ninguno a propósito) |

## Bucle nocturno (fase 4 → 5 cada noche)
1. `python ops/nightly_review.py journal/<fecha>.jsonl` → escribe `review/<fecha>/review.md` y `calibrator.candidate.json`.
2. El CEREBRO (Opus) lee `review.md` y las escalaciones en `journal/escalations.jsonl`, y propone `config/schemas/<n>.json` con la versión incrementada. Solo puede tocar `instructions` y los campos de contexto. **Los umbrales de gates y de riesgo no se tocan** desde ese bucle: viven en `agent/policy.py` y `config/risk.json`, y cambiarlos exige un PR revisado.
3. Promoción automática solo si se cumple `review.should_promote` (Brier mejor + n ≥ 200 + `ops/APPROVE_<versión>`). Sin el archivo de aprobación no hay promoción.
