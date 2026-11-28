"""Deterministic state engine.

Turns a live order-book / trade stream into a compact numeric snapshot
(< 400 tokens) that is the ONLY thing the decision model (Jev) sees.

Causality rule: every event carries `recv_ts` (local arrival time, ms).
A snapshot built "as of" time T may only use events with recv_ts <= T.
Any attempt to feed a future event raises `CausalityError`. Exchange
timestamps are kept for diagnostics but are never used for ordering,
because exchange clocks can be ahead of ours.

All numbers (mid, spread, imbalance, realized vol, inventory, drawdown)
are computed here, in code. The model never computes them.
"""
from __future__ import annotations

import json
import math
from collections import deque
from dataclasses import dataclass, field
from typing import Deque, List, Optional, Tuple

MAX_SNAPSHOT_TOKENS = 400


class CausalityError(RuntimeError):
    """Raised when data from the future would leak into a snapshot."""


@dataclass(frozen=True)
class BookUpdate:
    recv_ts: int                       # ms, local clock
    bids: Tuple[Tuple[float, float], ...]  # (price, size), best first
    asks: Tuple[Tuple[float, float], ...]


@dataclass(frozen=True)
class Trade:
    recv_ts: int
    price: float
    size: float
    side: str  # "buy" (aggressor bought) | "sell"


@dataclass
class PortfolioView:
    """Portfolio facts supplied by the execution layer (already causal)."""
    position: float          # base units, signed
    equity: float            # quote currency, marked to market
    peak_equity: float
    day_start_equity: float


def estimate_tokens(text: str) -> int:
    """Conservative token estimate (~3 chars/token for dense numeric JSON)."""
    return math.ceil(len(text) / 3)


@dataclass
class StateEngine:
    symbol: str
    vol_window: int = 120            # number of mid samples for realized vol
    trade_window_ms: int = 60_000
    depth_levels: int = 5
    _last_ts: int = field(default=-1, init=False)
    _book: Optional[BookUpdate] = field(default=None, init=False)
    _mids: Deque[Tuple[int, float]] = field(default_factory=deque, init=False)
    _trades: Deque[Trade] = field(default_factory=deque, init=False)

    # ---------------------------------------------------------------- ingest
    def _check_monotonic(self, ts: int) -> None:
        if ts < self._last_ts:
            raise CausalityError(
                f"out-of-order event recv_ts={ts} < last={self._last_ts}")
        self._last_ts = ts

    def on_book(self, upd: BookUpdate) -> None:
        self._check_monotonic(upd.recv_ts)
        if not upd.bids or not upd.asks:
            return
        if upd.bids[0][0] >= upd.asks[0][0]:
            return  # crossed/locked book: ignore, never trade on it
        self._book = upd
        mid = (upd.bids[0][0] + upd.asks[0][0]) / 2
        self._mids.append((upd.recv_ts, mid))
        while len(self._mids) > self.vol_window + 1:
            self._mids.popleft()

    def on_trade(self, tr: Trade) -> None:
        self._check_monotonic(tr.recv_ts)
        self._trades.append(tr)

    # -------------------------------------------------------------- features
    def snapshot(self, as_of: int, pf: PortfolioView,
                 context: Optional[dict] = None) -> dict:
        """Build the compact snapshot as of `as_of` (ms)."""
        if as_of < self._last_ts:
            raise CausalityError(
                f"snapshot as_of={as_of} precedes ingested data ts={self._last_ts}")
        if self._book is None:
            raise ValueError("no valid book yet")
        b = self._book
        best_bid, best_ask = b.bids[0][0], b.asks[0][0]
        mid = (best_bid + best_ask) / 2
        spread_bps = (best_ask - best_bid) / mid * 1e4

        bid_depth = sum(s for _, s in b.bids[: self.depth_levels])
        ask_depth = sum(s for _, s in b.asks[: self.depth_levels])
        imbalance = (bid_depth - ask_depth) / (bid_depth + ask_depth) \
            if bid_depth + ask_depth > 0 else 0.0

        # realized vol of log mid returns (per-sample, then expressed in bps)
        mids = [m for _, m in self._mids]
        rets = [math.log(mids[i] / mids[i - 1]) for i in range(1, len(mids))]
        if len(rets) >= 2:
            mu = sum(rets) / len(rets)
            var = sum((r - mu) ** 2 for r in rets) / (len(rets) - 1)
            rv_bps = math.sqrt(var) * 1e4
        else:
            rv_bps = 0.0
        ret_window_bps = (math.log(mids[-1] / mids[0]) * 1e4) if len(mids) > 1 else 0.0

        cutoff = as_of - self.trade_window_ms
        while self._trades and self._trades[0].recv_ts < cutoff:
            self._trades.popleft()
        buy_v = sum(t.size for t in self._trades if t.side == "buy")
        sell_v = sum(t.size for t in self._trades if t.side == "sell")
        flow_imb = (buy_v - sell_v) / (buy_v + sell_v) if buy_v + sell_v > 0 else 0.0

        dd = 1 - pf.equity / pf.peak_equity if pf.peak_equity > 0 else 0.0
        day_pnl = pf.equity / pf.day_start_equity - 1 if pf.day_start_equity > 0 else 0.0

        snap = {
            "sym": self.symbol,
            "t": as_of,
            "age_ms": as_of - b.recv_ts,
            "mid": round(mid, 6),
            "spr_bps": round(spread_bps, 2),
            "imb": round(imbalance, 3),
            "flow_imb": round(flow_imb, 3),
            "rv_bps": round(rv_bps, 2),
            "ret_bps": round(ret_window_bps, 1),
            "inv": round(pf.position, 6),
            "inv_usd": round(pf.position * mid, 2),
            "dd": round(dd, 4),
            "day_pnl": round(day_pnl, 4),
        }
        if context:
            # slow-moving research context (regime inputs) - must be causal too
            for k, v in context.items():
                if isinstance(v, dict) and "as_of" in v and v["as_of"] > as_of:
                    raise CausalityError(f"context field {k} is from the future")
            snap["ctx"] = {k: (v["v"] if isinstance(v, dict) else v)
                           for k, v in context.items()}
        text = to_prompt(snap)
        if estimate_tokens(text) >= MAX_SNAPSHOT_TOKENS:
            raise ValueError(f"snapshot too large: ~{estimate_tokens(text)} tokens")
        return snap


def to_prompt(snap: dict) -> str:
    return json.dumps(snap, separators=(",", ":"), sort_keys=True)


def replay(engine: StateEngine, events: List[object]) -> None:
    """Feed historical events in recv_ts order (for backtests)."""
    for ev in sorted(events, key=lambda e: e.recv_ts):
        (engine.on_book if isinstance(ev, BookUpdate) else engine.on_trade)(ev)
