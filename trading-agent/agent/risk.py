"""Hard deterministic risk layer. The model can never override this.

Checked before EVERY order, in this order:
  1. kill switch armed (file present => halt)       -> reject
  2. latched halt (drawdown breach)                 -> reject
  3. max drawdown from peak equity (15%)            -> latch halt + reject
  4. max daily loss                                 -> reject until next UTC day
  5. stale market data                              -> reject
  6. per-symbol and gross position limits           -> clip or reject
Risk-reducing orders (that shrink |position|) are allowed through
checks 4-6 so the system can always flatten. Only the kill switch
blocks them too (operator wants full stop).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Optional


@dataclass(frozen=True)
class RiskLimits:
    max_drawdown: float = 0.15
    max_daily_loss: float = 0.03
    max_position_usd: float = 2_000.0        # per symbol, absolute
    max_gross_usd: float = 5_000.0
    max_data_age_ms: int = 2_000
    kill_switch_path: str = "ops/KILL"


@dataclass(frozen=True)
class OrderIntent:
    symbol: str
    delta_qty: float     # signed base units
    price: float         # reference price for notional


@dataclass(frozen=True)
class RiskVerdict:
    approved: bool
    qty: float
    reason: str


@dataclass
class RiskManager:
    limits: RiskLimits
    root: Path = Path(".")
    halted: bool = False
    halt_reason: str = ""
    events: list = field(default_factory=list)

    def kill_switch_armed(self) -> bool:
        return (self.root / self.limits.kill_switch_path).exists()

    def check(self, intent: OrderIntent, *, positions: Dict[str, float],
              prices: Dict[str, float], equity: float, peak_equity: float,
              day_start_equity: float, data_age_ms: int) -> RiskVerdict:
        v = self._check(intent, positions, prices, equity, peak_equity,
                        day_start_equity, data_age_ms)
        self.events.append((intent, v))
        return v

    def _check(self, intent, positions, prices, equity, peak_equity,
               day_start_equity, data_age_ms) -> RiskVerdict:
        if self.kill_switch_armed():
            return RiskVerdict(False, 0.0, "kill_switch")
        if intent.delta_qty == 0 or intent.price <= 0 or equity <= 0:
            return RiskVerdict(False, 0.0, "invalid_intent")

        cur = positions.get(intent.symbol, 0.0)
        new = cur + intent.delta_qty
        reducing = abs(new) < abs(cur) and (new == 0 or (new > 0) == (cur > 0))

        dd = 1 - equity / peak_equity if peak_equity > 0 else 1.0
        if dd >= self.limits.max_drawdown and not self.halted:
            self.halted = True
            self.halt_reason = f"max_drawdown {dd:.2%}"
        if self.halted and not reducing:
            return RiskVerdict(False, 0.0, f"halted:{self.halt_reason}")
        if reducing:
            return RiskVerdict(True, intent.delta_qty, "reducing")

        day_loss = 1 - equity / day_start_equity if day_start_equity > 0 else 1.0
        if day_loss >= self.limits.max_daily_loss:
            return RiskVerdict(False, 0.0, f"daily_loss {day_loss:.2%}")
        if data_age_ms > self.limits.max_data_age_ms:
            return RiskVerdict(False, 0.0, f"stale_data {data_age_ms}ms")

        # per-symbol cap: clip the increase to what fits
        cap_qty = self.limits.max_position_usd / intent.price
        allowed_new = max(-cap_qty, min(cap_qty, new))
        qty = allowed_new - cur
        # gross cap across symbols
        gross_other = sum(abs(q) * prices.get(s, 0.0)
                          for s, q in positions.items() if s != intent.symbol)
        room = self.limits.max_gross_usd - gross_other
        if room <= 0:
            return RiskVerdict(False, 0.0, "gross_limit")
        if abs(allowed_new) * intent.price > room:
            allowed_new = (room / intent.price) * (1 if allowed_new > 0 else -1)
            qty = allowed_new - cur
        if qty == 0 or (qty > 0) != (intent.delta_qty > 0):
            return RiskVerdict(False, 0.0, "position_limit")
        reason = "ok" if abs(qty - intent.delta_qty) < 1e-12 else "clipped"
        return RiskVerdict(True, qty, reason)

    def reset_halt(self, operator_ack: Optional[str]) -> None:
        """Only a human can clear a drawdown halt."""
        if not operator_ack:
            raise PermissionError("operator acknowledgement required")
        self.halted = False
        self.halt_reason = ""
