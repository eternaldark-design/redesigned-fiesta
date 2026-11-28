"""Execution layer. Paper broker by default.

A live adapter must implement the same interface and is only selected
when env TRADING_MODE=live AND ops/LIVE_APPROVED exists (operator gate).
No live adapter ships in this repo on purpose.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Protocol


@dataclass(frozen=True)
class Fill:
    ts: int
    symbol: str
    qty: float
    price: float
    fee: float


class Broker(Protocol):
    def submit(self, ts: int, symbol: str, qty: float, bid: float,
               ask: float) -> Fill: ...


@dataclass
class PaperBroker:
    """Fills marketable orders at the touch plus slippage, minus fees."""
    fee_bps: float = 4.5
    slippage_bps: float = 2.0
    cash: float = 10_000.0
    positions: Dict[str, float] = field(default_factory=dict)
    fills: List[Fill] = field(default_factory=list)

    def submit(self, ts, symbol, qty, bid, ask) -> Fill:
        ref = ask if qty > 0 else bid
        slip = ref * self.slippage_bps / 1e4
        px = ref + slip if qty > 0 else ref - slip
        fee = abs(qty) * px * self.fee_bps / 1e4
        self.cash -= qty * px + fee
        self.positions[symbol] = self.positions.get(symbol, 0.0) + qty
        f = Fill(ts, symbol, qty, px, fee)
        self.fills.append(f)
        return f

    def equity(self, marks: Dict[str, float]) -> float:
        return self.cash + sum(q * marks.get(s, 0.0)
                               for s, q in self.positions.items())
