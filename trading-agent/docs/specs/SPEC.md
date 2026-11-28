# SPEC: agente de trading cripto 24/7 (CEREBRO / REFLEJO)

## Objetivo
Encontrar y ejecutar configuraciones asimétricas sin poner nunca el capital en riesgo de ruina. Si sobrevivir y parecer rentable entran en conflicto, gana sobrevivir.

## Arquitectura
```
 feeds L2/trades ──► StateEngine (código, causal, <400 tokens)
                         │ snapshot
                         ▼
                   Jev.decide (REFLEJO, ~ms, tipado + probabilidades)
                         │ Decision (falla cerrado → neutral)
                         ▼
                   policy.decide (gates + Kelly calibrado ≤ ¼)
                         │ Action           └── escalate ──► cola → Opus (CEREBRO)
                         ▼                                    solo hold/flatten/pause
                   RiskManager.check (kill switch, DD 15%, pérdida diaria, límites)
                         │ RiskVerdict
                         ▼
                   Broker (paper por defecto) ──► journal JSONL ──► revisión nocturna
```

## Invariantes (cada una tiene un test)
1. Ningún campo del snapshot usa datos con `recv_ts > as_of`.
2. Jev no produce tamaños, precios ni umbrales. Si su salida es inválida o hay timeout → `FAIL_CLOSED`.
3. Para abrir hace falta: `setup_quality ≥ 2`, `direction_p > 0.80`, `risk_state == safe`, `toxic_flow == False` y un régimen distinto de crisis.
4. Tamaño = Kelly(p calibrada, neta de costes) × ≤ 0.25. Sin historial, la p calibrada es el punto de equilibrio, así que el tamaño es 0.
5. El kill switch (`ops/KILL`) bloquea todas las órdenes. Un drawdown ≥ 15% bloquea la operativa hasta que un humano lo resetee; mientras tanto solo se permiten órdenes que reducen posición.
6. Una confianza mínima < 0.60 o el régimen crisis → escalación. La escalación nunca abre riesgo.
