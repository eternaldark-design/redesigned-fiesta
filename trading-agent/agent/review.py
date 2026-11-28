"""Nightly review: read every decision, fill and miss; score calibration;
refit the calibrator; propose (never auto-promote) a new schema version.

Labeling: a decision at time t with direction d is a "hit" if the mid
moved in direction d by more than the round-trip cost within `horizon`
journal steps. Neutral/hold decisions are scored as "misses avoided" or
"misses" to track opportunity cost, but do not enter the Brier score.

Promotion of a new schema/calibrator requires: candidate Brier better
than current on the SAME out-of-sample window AND operator approval
(ops/APPROVE_<version> file). This is the AgenKit "review -> ship" gate.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import List, Tuple

from .policy import Calibrator, PolicyConfig, breakeven_p


def brier(pairs: List[Tuple[float, int]]) -> float:
    return sum((p - y) ** 2 for p, y in pairs) / len(pairs) if pairs else float("nan")


def load_journal(path: Path) -> List[dict]:
    return [json.loads(l) for l in Path(path).read_text().splitlines() if l.strip()]


def _target_before_stop(path: List[float], entry: float, sign: int,
                        stop_bps: float, target_bps: float) -> int:
    for m in path:
        r = sign * (m / entry - 1) * 1e4
        if r <= -stop_bps:
            return 0
        if r >= target_bps:
            return 1
    return 0  # neither hit within horizon: conservative = loss


def label(records: List[dict], horizon: int, stop_bps: float,
          reward_risk: float):
    """Counterfactual labels for EVERY directional call (filled or not), so
    calibration does not depend on which trades the gates let through."""
    pairs, misses = [], 0
    target_bps = stop_bps * reward_risk
    for i in range(max(0, len(records) - horizon)):
        r = records[i]
        d = r["decision"]
        path = [x["mid"] for x in records[i + 1: i + 1 + horizon]]
        if d["direction"] in ("long", "short"):
            sign = 1 if d["direction"] == "long" else -1
            pairs.append((d["direction_p"],
                          _target_before_stop(path, r["mid"], sign, stop_bps, target_bps)))
        elif any(abs(m / r["mid"] - 1) * 1e4 >= target_bps for m in path):
            misses += 1
    return pairs, misses


@dataclass
class ReviewReport:
    n_decisions: int
    n_scored: int
    n_fills: int
    n_rejects: int
    missed_big_moves: int
    brier_raw: float
    brier_calibrated: float
    brier_baseline: float        # always predicting the base rate
    fees_paid: float
    reject_reasons: dict

    def to_markdown(self) -> str:
        rows = "\n".join(f"| {k} | {v} |" for k, v in self.__dict__.items())
        return "| métrica | valor |\n|---|---|\n" + rows


def nightly_review(journal: Path, out_dir: Path, horizon: int = 60,
                   stop_bps: float = 150.0, reward_risk: float = 1.5) -> ReviewReport:
    recs = load_journal(journal)
    pairs, misses = label(recs, horizon, stop_bps, reward_risk)
    # time-ordered split: fit on first 70%, score on last 30% (no leakage)
    cut = int(len(pairs) * 0.7)
    train, test = pairs[:cut], pairs[cut:]
    be = breakeven_p(PolicyConfig(reward_risk=reward_risk, stop_bps=stop_bps))
    cal = Calibrator(center=be).fit(train)
    base = (sum(y for _, y in train) / len(train)) if train else 0.5
    rejects: dict = {}
    fees, fills = 0.0, 0
    for r in recs:
        if r.get("verdict") and not r["verdict"]["approved"]:
            k = r["verdict"]["reason"].split(":")[0].split(" ")[0]
            rejects[k] = rejects.get(k, 0) + 1
        if r.get("fill"):
            fills += 1
            fees += r["fill"]["fee"]
    rep = ReviewReport(
        n_decisions=len(recs), n_scored=len(pairs), n_fills=fills,
        n_rejects=sum(rejects.values()), missed_big_moves=misses,
        brier_raw=round(brier(test), 5),
        brier_calibrated=round(brier([(cal(p), y) for p, y in test]), 5),
        brier_baseline=round(brier([(base, y) for _, y in test]), 5),
        fees_paid=round(fees, 4), reject_reasons=rejects)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "calibrator.candidate.json").write_text(json.dumps(cal.to_dict()))
    (out_dir / "review.md").write_text(rep.to_markdown())
    return rep


def should_promote(rep: ReviewReport, approval_file: Path) -> bool:
    better = (not math.isnan(rep.brier_calibrated)
              and rep.brier_calibrated < rep.brier_raw
              and rep.brier_calibrated <= rep.brier_baseline)
    return better and rep.n_scored >= 200 and approval_file.exists()
