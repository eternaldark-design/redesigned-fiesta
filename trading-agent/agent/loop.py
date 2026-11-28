"""Live decision loop: one iteration per closed candle / block.

  events -> StateEngine.snapshot -> Jev.decide -> policy.decide
         -> RiskManager.check -> Broker.submit -> journal

Every step is logged to a JSONL journal that the nightly review reads.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .escalation import EscalationQueue
from .execution import PaperBroker
from .jev_client import DecisionModel
from .policy import Action, Calibrator, PolicyConfig, decide, risk_to_qty
from .risk import OrderIntent, RiskManager
from .state_engine import PortfolioView, StateEngine


@dataclass
class Loop:
    symbol: str
    engine: StateEngine
    model: DecisionModel
    spec: dict
    calibrator: Calibrator
    risk: RiskManager
    broker: PaperBroker
    journal_path: Path
    escalations: EscalationQueue
    cfg: PolicyConfig = PolicyConfig()
    peak_equity: float = 0.0
    day_start_equity: float = 0.0
    context: Optional[dict] = None

    def _log(self, rec: dict) -> None:
        self.journal_path.parent.mkdir(parents=True, exist_ok=True)
        with self.journal_path.open("a") as f:
            f.write(json.dumps(rec, default=str) + "\n")

    def step(self, now_ms: int) -> Action:
        book = self.engine._book
        if book is None:
            return Action("hold", None, 0.0, "no_book")
        bid, ask = book.bids[0][0], book.asks[0][0]
        mid = (bid + ask) / 2
        marks = {self.symbol: mid}
        equity = self.broker.equity(marks)
        self.peak_equity = max(self.peak_equity, equity)
        if self.day_start_equity <= 0:
            self.day_start_equity = equity
        pos = self.broker.positions.get(self.symbol, 0.0)
        pf = PortfolioView(pos, equity, self.peak_equity, self.day_start_equity)

        snap = self.engine.snapshot(now_ms, pf, self.context)
        d = self.model.decide(snap, self.spec)
        act = decide(d, self.calibrator, self.cfg, pos)

        if act.kind == "escalate" or d.regime == "crisis":
            self.escalations.push(now_ms, snap, d, act.reason)

        intent_qty = 0.0
        if act.kind == "flatten" and pos != 0:
            intent_qty = -pos
        elif act.kind == "open":
            target = risk_to_qty(act.risk_fraction, equity, mid, self.cfg.stop_bps)
            target = target if act.side == "long" else -target
            intent_qty = target - pos

        verdict, fill = None, None
        if intent_qty != 0:
            verdict = self.risk.check(
                OrderIntent(self.symbol, intent_qty, mid),
                positions=dict(self.broker.positions), prices=marks,
                equity=equity, peak_equity=self.peak_equity,
                day_start_equity=self.day_start_equity,
                data_age_ms=snap["age_ms"])
            if verdict.approved:
                fill = self.broker.submit(now_ms, self.symbol, verdict.qty, bid, ask)

        self._log({"ts": now_ms, "snap": snap, "decision": d.__dict__,
                   "action": act.__dict__,
                   "verdict": verdict.__dict__ if verdict else None,
                   "fill": fill.__dict__ if fill else None,
                   "equity": equity, "mid": mid})
        return act
