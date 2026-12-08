import pytest
from pydantic import ValidationError

from app.services.risk import RiskInput, compute, liquidation_price


def test_size_respects_risk_including_costs():
    r = compute(RiskInput(direction="long", capital=10_000, risk_pct=1, entry=100, stop=98, take_profits=[104, 106]))
    assert abs(r["max_loss_at_stop"] - 100) < 1e-6
    assert r["quantity"] < 50  # costs make the size smaller than 100/2
    assert r["take_profits"][0]["gross_rr"] == 2.0 and r["take_profits"][0]["net_pnl"] < 200


def test_short_validation():
    with pytest.raises(ValidationError):
        RiskInput(direction="short", capital=1000, risk_pct=1, entry=100, stop=99)


def test_liquidation_formula():
    assert abs(liquidation_price("long", 100, 10, 0.005) - 90 / 0.995) < 1e-9
    assert liquidation_price("short", 100, 10, 0.005) > 100


def test_high_leverage_warnings_and_liq_before_stop():
    r = compute(RiskInput(direction="long", capital=1000, risk_pct=1, entry=100, stop=90, leverage=50))
    joined = " ".join(r["warnings"])
    assert "> 10x" in joined and "DANGER" in joined and r["stop_before_liquidation"] is False


def test_never_suggests_high_leverage_by_default():
    r = compute(RiskInput(direction="long", capital=10_000, risk_pct=1, entry=100, stop=95))
    assert r["leverage_used_for_estimates"] <= 2
