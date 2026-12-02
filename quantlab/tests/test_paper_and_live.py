import json

import pandas as pd
import pytest

from quantlab.backtest import BacktestConfig, buy_and_hold, run_backtest
from quantlab.data.synthetic import make_synthetic_prices
from quantlab.execution import live_guard
from quantlab.paper import MODE_LABEL, PaperTrader
from quantlab.reports import HtmlReport, plot_drawdown, plot_equity, save_fig
from quantlab.strategies import AlwaysLong, MovingAverageCross

PRICES = make_synthetic_prices(n_days=300, n_assets=1, seed=4)


def test_paper_trader_logs_and_is_idempotent(tmp_path):
    trader = PaperTrader(AlwaysLong(), BacktestConfig(), name="t", base_dir=tmp_path)
    out = trader.step(PRICES.iloc[:200])
    assert out["status"] == "ok" and len(out["fills"]) == 1
    assert trader.step(PRICES.iloc[:200])["status"] == "skipped"
    out2 = trader.step(PRICES.iloc[:201])
    assert out2["status"] == "ok"
    lines = [json.loads(l) for l in trader.log_path.read_text().splitlines()]
    assert all(l["mode"] == MODE_LABEL for l in lines)
    assert {l["type"] for l in lines} >= {"signal", "simulated_fill"}
    state = json.loads(trader.state_path.read_text())
    assert state["equity"] > 0


def test_paper_trader_flat_signal_no_fills(tmp_path):
    trader = PaperTrader(MovingAverageCross(fast=10, slow=50), BacktestConfig(), name="m", base_dir=tmp_path)
    out = trader.step(PRICES.iloc[:30])  # sin historia suficiente -> señal 0
    assert out["fills"] == []


def test_live_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv("QUANTLAB_ENABLE_LIVE", raising=False)
    with pytest.raises(live_guard.LiveTradingDisabled):
        live_guard.submit_live_order(max_usd=100)


def test_live_requires_exact_confirmation(monkeypatch):
    monkeypatch.setenv("QUANTLAB_ENABLE_LIVE", "1")
    with pytest.raises(live_guard.LiveTradingDisabled):
        live_guard.require_live_confirmation(100, input_fn=lambda _: "si")
    # Incluso confirmado, no hay conector: NotImplementedError
    live_guard.require_live_confirmation(100, input_fn=lambda _: "ENTIENDO EL RIESGO Y AUTORIZO HASTA 100 USD")


def test_report_writes_html(tmp_path):
    res = run_backtest(PRICES, AlwaysLong().generate_signals(PRICES), BacktestConfig(), name="s")
    bh = buy_and_hold(PRICES, BacktestConfig(), name="bh")
    eq = {"s": res.equity, "bh": bh.equity}
    rep = HtmlReport("Prueba", PRICES.attrs["source"])
    rep.image(save_fig(plot_equity(eq, {"bh"}), tmp_path / "eq.png"), "eq")
    rep.image(save_fig(plot_drawdown(eq, {"bh"}), tmp_path / "dd.png"), "dd")
    rep.table(pd.DataFrame({"s": res.metrics(), "bh": bh.metrics()}).T)
    path = rep.save(tmp_path / "r.html")
    text = path.read_text()
    assert "SINTÉTICO" in text and "no constituyen asesoría" in text
    assert (tmp_path / "eq.png").exists()
