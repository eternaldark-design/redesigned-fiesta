import json
import tempfile
from pathlib import Path

import pytest

from agent.escalation import EscalationQueue, apply_recommendation
from agent.execution import PaperBroker
from agent.jev_client import JevHTTPClient, ScriptedModel
from agent.loop import Loop
from agent.policy import (Calibrator, PolicyConfig, breakeven_p, decide,
                          kelly_fraction)
from agent.review import brier, label, nightly_review, should_promote
from agent.risk import OrderIntent, RiskLimits, RiskManager
from agent.schema import FAIL_CLOSED, Decision, SchemaError, load_schema, parse_decision
from agent.state_engine import (BookUpdate, CausalityError, PortfolioView,
                                StateEngine, Trade, estimate_tokens, to_prompt)

ROOT = Path(__file__).resolve().parents[1]
PF = PortfolioView(0.0, 10_000, 10_000, 10_000)


def book(ts, mid, spr=1.0, bsz=1.0, asz=1.0):
    return BookUpdate(ts, tuple((mid - spr / 2 - i, bsz) for i in range(5)),
                      tuple((mid + spr / 2 + i, asz) for i in range(5)))


def dec(**kw):
    base = dict(regime="trending", regime_p=0.9, direction="long",
                direction_p=0.9, toxic_flow=False, toxic_p=0.1,
                setup_quality=3, risk_state="safe", risk_state_p=0.9)
    base.update(kw)
    return Decision(**base)


def proven_cal(p_hit=0.7, n=500):
    pairs = [(0.9, 1)] * int(n * p_hit) + [(0.9, 0)] * int(n * (1 - p_hit))
    return Calibrator.pessimistic(PolicyConfig()).fit(pairs)


# ------------------------------------------------------------ state engine
def test_snapshot_fields_and_token_budget():
    e = StateEngine("BTC-USD")
    for i in range(50):
        e.on_book(book(1000 + i, 60_000 + (i % 3) * 7, bsz=3, asz=1))
    e.on_trade(Trade(1049, 60_000, 2, "buy"))
    s = e.snapshot(1050, PF, {"funding": {"v": 0.0001, "as_of": 900}})
    assert s["imb"] == 0.5 and s["flow_imb"] == 1.0
    assert s["spr_bps"] > 0 and s["rv_bps"] > 0 and s["dd"] == 0
    assert estimate_tokens(to_prompt(s)) < 400


def test_causality_out_of_order_and_future_context():
    e = StateEngine("X")
    e.on_book(book(100, 10))
    with pytest.raises(CausalityError):
        e.on_book(book(99, 10))
    with pytest.raises(CausalityError):
        e.snapshot(50, PF)
    with pytest.raises(CausalityError):
        e.snapshot(200, PF, {"oi": {"v": 1, "as_of": 201}})


def test_crossed_book_ignored():
    e = StateEngine("X")
    e.on_book(BookUpdate(1, ((11, 1),), ((10, 1),)))
    with pytest.raises(ValueError):
        e.snapshot(2, PF)


# ------------------------------------------------------------ schema
def test_parse_rejects_bad_values():
    good = {"regime": {"value": "trending", "p": .9},
            "direction": {"value": "long", "p": .9},
            "toxic_flow": {"value": False, "p": .1},
            "setup_quality": {"value": 2, "p": .8},
            "risk_state": {"value": "safe", "p": .9}}
    assert parse_decision(good).direction == "long"
    for f, bad in [("regime", "moon"), ("setup_quality", 4),
                   ("toxic_flow", "no"), ("direction", "up")]:
        raw = json.loads(json.dumps(good)); raw[f]["value"] = bad
        with pytest.raises(SchemaError):
            parse_decision(raw)


def test_all_shipped_schemas_valid():
    files = list((ROOT / "config/schemas").glob("*.json"))
    assert len(files) >= 5
    for f in files:
        load_schema(f)


def test_http_client_fails_closed_without_key():
    assert JevHTTPClient(base_url="", api_key="").decide({}, {"fields": {}}) is FAIL_CLOSED


def test_scripted_model_fails_closed_on_garbage():
    assert ScriptedModel(lambda s: {"x": 1}).decide({}, {}) is FAIL_CLOSED


# ------------------------------------------------------------ policy
def test_gates():
    cal = proven_cal()
    assert decide(dec(), cal).kind == "open"
    assert decide(dec(setup_quality=1), cal).kind == "hold"
    assert decide(dec(direction_p=0.80), cal).kind == "hold"   # strictly > 0.80
    assert decide(dec(risk_state="near_limit"), cal).kind == "hold"
    assert decide(dec(toxic_flow=True), cal).kind == "hold"
    assert decide(dec(direction="neutral"), cal).kind == "hold"


def test_escalation_rules():
    cal = proven_cal()
    assert decide(dec(regime_p=0.55), cal).kind == "escalate"
    assert decide(dec(regime="crisis"), cal).kind == "escalate"
    assert decide(dec(regime="crisis"), cal, position=1.0).kind == "flatten"


def test_unproven_model_gets_zero_size():
    a = decide(dec(direction_p=0.99), Calibrator.pessimistic(PolicyConfig()))
    assert a.kind == "hold" and "no_edge" in a.reason


def test_quarter_kelly_cap():
    cfg = PolicyConfig(kelly_fraction=1.0)  # someone tries full Kelly
    a = decide(dec(), proven_cal(), cfg)
    full = kelly_fraction(proven_cal()(0.9), cfg.reward_risk, cfg.cost_bps / cfg.stop_bps)
    assert a.risk_fraction == pytest.approx(full * 0.25)


def test_kelly_zero_when_costs_eat_edge():
    assert kelly_fraction(0.6, 0.05, 0.1) == 0.0
    assert breakeven_p(PolicyConfig()) > 0.4


# ------------------------------------------------------------ risk
def rm(tmp):
    return RiskManager(RiskLimits(kill_switch_path="KILL"), root=Path(tmp))


def chk(r, qty, pos=0.0, equity=10_000, peak=10_000, day=10_000, age=10):
    return r.check(OrderIntent("X", qty, 100.0), positions={"X": pos},
                   prices={"X": 100.0}, equity=equity, peak_equity=peak,
                   day_start_equity=day, data_age_ms=age)


def test_kill_switch_blocks_everything(tmp_path):
    r = rm(tmp_path); (tmp_path / "KILL").touch()
    assert not chk(r, 1).approved
    assert not chk(r, -1, pos=1).approved


def test_drawdown_latches_and_allows_only_reduction(tmp_path):
    r = rm(tmp_path)
    assert not chk(r, 1, pos=1, equity=8_400).approved
    assert r.halted
    assert chk(r, -1, pos=1, equity=9_900).approved        # can still flatten
    assert not chk(r, 1, pos=0, equity=9_900).approved     # stays latched
    with pytest.raises(PermissionError):
        r.reset_halt(None)
    r.reset_halt("operator: reviewed incident")
    assert chk(r, 1, equity=9_900, peak=9_900).approved


def test_daily_loss_and_stale_data(tmp_path):
    r = rm(tmp_path)
    assert "daily_loss" in chk(r, 1, equity=9_650, peak=10_000, day=10_000).reason
    assert "stale" in chk(r, 1, age=5_000).reason


def test_position_clip(tmp_path):
    r = rm(tmp_path)
    v = chk(r, 100)               # $10k requested, cap $2k
    assert v.approved and v.qty == pytest.approx(20) and v.reason == "clipped"
    assert not chk(r, 1, pos=20).approved


# ------------------------------------------------------------ loop + review
def test_end_to_end_paper_loop_and_review(tmp_path):
    spec = load_schema(ROOT / "config/schemas/btc_trend.json")
    e = StateEngine("BTC-USD")
    model = ScriptedModel(lambda s: {
        "regime": {"value": "trending", "p": .9},
        "direction": {"value": "long" if s["imb"] > 0 else "neutral", "p": .9},
        "toxic_flow": {"value": False, "p": .1},
        "setup_quality": {"value": 3, "p": .9},
        "risk_state": {"value": "safe", "p": .9}})
    lp = Loop("BTC-USD", e, model, spec, proven_cal(), rm(tmp_path),
              PaperBroker(), tmp_path / "j.jsonl",
              EscalationQueue(tmp_path / "esc.jsonl"))
    for i in range(300):
        e.on_book(book(1_000 * i, 60_000 + 5 * i, bsz=2, asz=1))
        lp.step(1_000 * i + 1)
    assert lp.broker.positions["BTC-USD"] > 0
    # cap is enforced on order notional at decision time (entry ~60k)
    assert abs(lp.broker.positions["BTC-USD"]) * 60_000 <= 2_000 + 1e-6
    rep = nightly_review(tmp_path / "j.jsonl", tmp_path / "out", horizon=30)
    assert rep.n_scored > 0 and rep.n_fills >= 1
    assert (tmp_path / "out/calibrator.candidate.json").exists()
    assert not should_promote(rep, tmp_path / "APPROVE_x")  # no human approval


def test_brier_and_label():
    assert brier([(1.0, 1), (0.0, 0)]) == 0
    recs = [{"mid": 100 + i, "decision": {"direction": "long", "direction_p": .9}}
            for i in range(10)]
    pairs, _ = label(recs, horizon=5, stop_bps=100, reward_risk=1.5)
    assert pairs[0] == (.9, 1)


def test_deep_model_cannot_open_risk():
    assert apply_recommendation("increase_limits") == "hold"
    assert apply_recommendation("flatten") == "flatten"
