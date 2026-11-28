"""Escalation to the deep model (the BRAIN, Opus) for a slow re-read.

The live loop never blocks on this. Escalations are appended to a JSONL
queue; a separate worker (or the nightly review) processes them.
The deep model's answer can only (a) confirm hold, (b) recommend
flattening, or (c) recommend pausing a symbol. It can never raise
limits or open risk - those paths do not exist in code.
"""
from __future__ import annotations

import json
from pathlib import Path

ALLOWED_RECOMMENDATIONS = {"hold", "flatten", "pause_symbol"}


class EscalationQueue:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def push(self, ts: int, snapshot: dict, decision, reason: str) -> None:
        rec = {"ts": ts, "reason": reason, "snapshot": snapshot,
               "decision": decision.__dict__}
        with self.path.open("a") as f:
            f.write(json.dumps(rec) + "\n")


def apply_recommendation(rec: str) -> str:
    """Whitelist filter for deep-model output. Unknown -> hold."""
    return rec if rec in ALLOWED_RECOMMENDATIONS else "hold"
