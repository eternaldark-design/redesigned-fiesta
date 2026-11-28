"""Decision policy: code owns every threshold and every size.

Gate (all must hold to open/increase risk):
  setup_quality >= 2
  direction in {long, short} with direction_p > 0.80
  risk_state == "safe"
  toxic_flow is False
  regime != "crisis"
Escalation to the deep model (Opus) when min confidence < 0.60 or
regime == "crisis". Escalation never opens risk; it can only hold/reduce.

Sizing: fractional Kelly on a CALIBRATED win probability, net of costs,
capped at quarter Kelly, then capped again by the risk layer.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Tuple

from .schema import Decision


@dataclass(frozen=True)
class PolicyConfig:
    min_setup_quality: int = 2
    min_direction_p: float = 0.80
    escalate_below_p: float = 0.60
    kelly_fraction: float = 0.25        # hard cap: quarter Kelly
    reward_risk: float = 1.5            # target / stop distance (from strategy)
    cost_bps: float = 12.0              # fees + expected slippage, round trip
    stop_bps: float = 150.0             # stop distance used for R


@dataclass(frozen=True)
class Action:
    kind: str              # "open", "hold", "flatten", "escalate"
    side: Optional[str]    # "long"/"short"
    risk_fraction: float   # fraction of equity put AT RISK (stop distance)
    reason: str


class Calibrator:
    """Maps raw model probability -> empirical hit rate (target before stop)
    via buckets with Beta shrinkage toward `center`. Fitted nightly.

    `center` defaults to the BREAKEVEN win rate of the strategy, so with no
    evidence Kelly is ~0 and the system does not size up on an unproven
    model. Size only grows as realized hit rates beat breakeven."""

    def __init__(self, edges: Optional[List[float]] = None, prior: float = 20.0,
                 center: float = 0.45):
        self.edges = edges or [0.0, 0.6, 0.7, 0.8, 0.85, 0.9, 0.95, 1.0001]
        self.prior = prior
        self.center = center
        self.hits = [0.0] * (len(self.edges) - 1)
        self.n = [0.0] * (len(self.edges) - 1)

    @classmethod
    def pessimistic(cls, cfg: "PolicyConfig") -> "Calibrator":
        """No evidence yet => calibrated p == breakeven => Kelly == 0."""
        return cls(center=breakeven_p(cfg))

    def _bucket(self, p: float) -> int:
        for i in range(len(self.edges) - 1):
            if self.edges[i] <= p < self.edges[i + 1]:
                return i
        return len(self.edges) - 2

    def fit(self, pairs: List[Tuple[float, int]]) -> "Calibrator":
        self.hits = [0.0] * (len(self.edges) - 1)
        self.n = [0.0] * (len(self.edges) - 1)
        for p, y in pairs:
            i = self._bucket(p)
            self.n[i] += 1
            self.hits[i] += y
        return self

    def __call__(self, p: float) -> float:
        i = self._bucket(p)
        return (self.hits[i] + self.prior * self.center) / (self.n[i] + self.prior)

    def to_dict(self) -> dict:
        return {"edges": self.edges, "prior": self.prior, "center": self.center,
                "hits": self.hits, "n": self.n}

    @classmethod
    def from_dict(cls, d: dict) -> "Calibrator":
        c = cls(d["edges"], d["prior"], d.get("center", 0.45))
        c.hits, c.n = list(d["hits"]), list(d["n"])
        return c


def kelly_fraction(p_win: float, reward_risk: float, cost_r: float) -> float:
    """Full-Kelly fraction of equity to RISK for a binary bet paying
    (reward_risk - cost_r) on win and losing (1 + cost_r) on loss."""
    b_win = reward_risk - cost_r
    b_loss = 1 + cost_r
    if b_win <= 0:
        return 0.0
    f = (p_win * b_win - (1 - p_win) * b_loss) / (b_win * b_loss)
    return max(0.0, f)


def breakeven_p(cfg: "PolicyConfig") -> float:
    cost_r = cfg.cost_bps / cfg.stop_bps
    b_win, b_loss = cfg.reward_risk - cost_r, 1 + cost_r
    return b_loss / (b_win + b_loss)


def decide(d: Decision, cal: Calibrator, cfg: PolicyConfig = PolicyConfig(),
           position: float = 0.0) -> Action:
    if d.regime == "crisis" or d.min_confidence < cfg.escalate_below_p:
        # deep re-read requested; meanwhile reduce if holding in crisis
        if position != 0 and d.regime == "crisis":
            return Action("flatten", None, 0.0, "crisis_regime")
        return Action("escalate", None, 0.0,
                      f"regime={d.regime} min_p={d.min_confidence:.2f}")
    if d.risk_state == "reduce" and position != 0:
        return Action("flatten", None, 0.0, "risk_state=reduce")
    gates = [
        (d.setup_quality >= cfg.min_setup_quality, "setup_quality"),
        (d.direction in ("long", "short"), "direction_neutral"),
        (d.direction_p > cfg.min_direction_p, "direction_p"),
        (d.risk_state == "safe", "risk_state"),
        (not d.toxic_flow, "toxic_flow"),
    ]
    failed = [name for ok, name in gates if not ok]
    if failed:
        return Action("hold", None, 0.0, "gate:" + ",".join(failed))
    p_cal = cal(d.direction_p)
    cost_r = cfg.cost_bps / cfg.stop_bps
    f = kelly_fraction(p_cal, cfg.reward_risk, cost_r)
    risk_frac = f * min(cfg.kelly_fraction, 0.25)  # never above quarter Kelly
    if risk_frac < 1e-6:  # numerically zero edge
        return Action("hold", None, 0.0, f"no_edge p_cal={p_cal:.3f}")
    return Action("open", d.direction, risk_frac,
                  f"p_raw={d.direction_p:.2f} p_cal={p_cal:.3f} kelly={f:.3f}")


def risk_to_qty(risk_fraction: float, equity: float, price: float,
                stop_bps: float) -> float:
    """Convert fraction-of-equity-at-risk into base quantity."""
    risk_usd = risk_fraction * equity
    stop_dist = price * stop_bps / 1e4
    return risk_usd / stop_dist if stop_dist > 0 else 0.0
