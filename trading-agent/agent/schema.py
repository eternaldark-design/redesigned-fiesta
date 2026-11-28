"""Typed Jev decision schema and validation.

Jev only *judges*: it returns typed fields with probabilities. It never
returns sizes, prices, thresholds or orders. Anything that fails
validation is treated as `neutral` with zero confidence (fail closed).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict

REGIMES = ("trending", "mean_reverting", "high_vol", "crisis")
DIRECTIONS = ("long", "short", "neutral")
RISK_STATES = ("safe", "near_limit", "reduce")

# Field spec sent to Jev. All fields are evaluated in parallel in ONE call.
BASE_FIELDS = {
    "regime": {"type": "choice", "options": list(REGIMES)},
    "direction": {"type": "choice", "options": list(DIRECTIONS)},
    "toxic_flow": {"type": "bool"},
    "setup_quality": {"type": "score", "min": 0, "max": 3},
    "risk_state": {"type": "choice", "options": list(RISK_STATES)},
}


class SchemaError(ValueError):
    pass


@dataclass(frozen=True)
class Decision:
    regime: str
    regime_p: float
    direction: str
    direction_p: float          # model probability of the chosen direction
    toxic_flow: bool
    toxic_p: float
    setup_quality: int
    risk_state: str
    risk_state_p: float
    latency_ms: float = 0.0
    schema_version: str = "unknown"

    @property
    def min_confidence(self) -> float:
        return min(self.regime_p, self.direction_p, self.risk_state_p)


def _prob(x) -> float:
    p = float(x)
    if not 0.0 <= p <= 1.0:
        raise SchemaError(f"probability out of range: {p}")
    return p


def parse_decision(raw: Dict, schema_version: str = "unknown",
                   latency_ms: float = 0.0) -> Decision:
    """Parse a normalized model response:
    {field: {"value": ..., "p": float}} for every field in BASE_FIELDS.
    """
    try:
        reg, dirn, tox = raw["regime"], raw["direction"], raw["toxic_flow"]
        sq, rs = raw["setup_quality"], raw["risk_state"]
    except (KeyError, TypeError) as e:
        raise SchemaError(f"missing field: {e}") from e
    if reg["value"] not in REGIMES:
        raise SchemaError(f"bad regime {reg['value']}")
    if dirn["value"] not in DIRECTIONS:
        raise SchemaError(f"bad direction {dirn['value']}")
    if rs["value"] not in RISK_STATES:
        raise SchemaError(f"bad risk_state {rs['value']}")
    if not isinstance(tox["value"], bool):
        raise SchemaError("toxic_flow must be bool")
    q = sq["value"]
    if isinstance(q, bool) or not isinstance(q, int) or not 0 <= q <= 3:
        raise SchemaError(f"bad setup_quality {q}")
    return Decision(
        regime=reg["value"], regime_p=_prob(reg["p"]),
        direction=dirn["value"], direction_p=_prob(dirn["p"]),
        toxic_flow=tox["value"], toxic_p=_prob(tox["p"]),
        setup_quality=q,
        risk_state=rs["value"], risk_state_p=_prob(rs["p"]),
        latency_ms=latency_ms, schema_version=schema_version,
    )


FAIL_CLOSED = Decision("crisis", 0.0, "neutral", 0.0, True, 1.0, 0,
                       "reduce", 0.0, schema_version="fail_closed")


def load_schema(path: Path) -> dict:
    spec = json.loads(Path(path).read_text())
    for f in BASE_FIELDS:
        if f not in spec["fields"]:
            raise SchemaError(f"schema {path} missing base field {f}")
    return spec
