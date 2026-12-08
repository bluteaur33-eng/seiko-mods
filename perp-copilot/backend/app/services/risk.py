"""Position-size / risk calculator. Purely informational: it prepares a trade YOU place yourself."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator


class RiskInput(BaseModel):
    direction: Literal["long", "short"]
    capital: float = Field(gt=0, description="capital available, quote currency")
    risk_pct: float = Field(gt=0, le=10, description="% of capital risked if the stop is hit")
    entry: float = Field(gt=0)
    stop: float = Field(gt=0)
    take_profits: list[float] = Field(default_factory=list, max_length=5)
    leverage: float | None = Field(default=None, gt=0, le=125, description="leverage you intend to use")
    taker_fee_pct: float = Field(default=0.05, ge=0, le=1)
    slippage_bps: float = Field(default=2.0, ge=0, le=200)
    funding_rate_pct: float = Field(default=0.01, description="per funding interval, %")
    funding_interval_h: float = Field(default=8.0, gt=0)
    expected_hold_h: float = Field(default=8.0, ge=0)
    maintenance_margin_pct: float = Field(default=0.5, ge=0, le=50, description="contract maintenance margin rate (tier 1)")

    @model_validator(mode="after")
    def _check(self) -> "RiskInput":
        if self.direction == "long" and self.stop >= self.entry:
            raise ValueError("for a LONG the stop must be below the entry")
        if self.direction == "short" and self.stop <= self.entry:
            raise ValueError("for a SHORT the stop must be above the entry")
        for tp in self.take_profits:
            if (tp - self.entry) * (1 if self.direction == "long" else -1) <= 0:
                raise ValueError("take profits must be in the trade direction")
        return self


def liquidation_price(direction: str, entry: float, leverage: float, mmr: float) -> float:
    """Isolated-margin estimate ignoring fees/funding: margin = notional / leverage.

    long:  liq = entry * (1 - 1/L) / (1 - mmr)
    short: liq = entry * (1 + 1/L) / (1 + mmr)
    The exchange's exact value depends on its tiers, fees and margin mode: ALWAYS check it on the exchange.
    """
    if direction == "long":
        return entry * (1 - 1 / leverage) / (1 - mmr)
    return entry * (1 + 1 / leverage) / (1 + mmr)


def compute(inp: RiskInput) -> dict:
    s = 1 if inp.direction == "long" else -1
    fee = inp.taker_fee_pct / 100
    slip = inp.slippage_bps / 1e4
    mmr = inp.maintenance_margin_pct / 100
    risk_amount = inp.capital * inp.risk_pct / 100

    eff_entry = inp.entry * (1 + s * slip)  # you pay the slippage
    eff_stop = inp.stop * (1 - s * slip)  # stop-market fills worse
    loss_per_unit = abs(eff_entry - eff_stop) + fee * (eff_entry + eff_stop)
    funding_per_unit = s * (inp.funding_rate_pct / 100) * inp.entry * (inp.expected_hold_h / inp.funding_interval_h)
    loss_per_unit += max(funding_per_unit, 0)  # positive funding is a cost for longs, negative for shorts
    qty = risk_amount / loss_per_unit
    notional = qty * inp.entry

    min_leverage = notional / inp.capital
    warnings: list[str] = []
    lev = inp.leverage or max(1.0, round(min_leverage + 0.4999))
    if inp.leverage and inp.leverage < min_leverage:
        warnings.append(
            f"Le levier {inp.leverage}x ne suffit pas pour cette taille avec ce capital (minimum ≈ {min_leverage:.2f}x). Réduire la taille ou le risque."
        )
    if lev > 10:
        warnings.append("Levier > 10x: une faible variation de prix peut liquider la position. Non recommandé.")
    if lev > 25:
        warnings.append("Levier > 25x: risque de liquidation extrême, sensible aux mèches et au slippage.")
    liq = liquidation_price(inp.direction, inp.entry, lev, mmr)
    stop_before_liq = (inp.stop - liq) * s > 0
    if not stop_before_liq:
        warnings.append("DANGER: le prix de liquidation estimé est atteint AVANT le stop loss. Baisser le levier.")
    elif abs(inp.stop - liq) < 0.25 * abs(inp.entry - inp.stop):
        warnings.append("Le prix de liquidation estimé est très proche du stop: marge de sécurité faible.")

    tps = []
    for tp in inp.take_profits:
        eff_tp = tp * (1 - s * slip)
        gain = qty * (abs(eff_tp - eff_entry) - fee * (eff_entry + eff_tp)) - qty * funding_per_unit
        tps.append(
            {
                "price": tp,
                "gross_rr": round(abs(tp - inp.entry) / abs(inp.entry - inp.stop), 2),
                "net_pnl": round(gain, 2),
                "net_rr": round(gain / risk_amount, 2),
            }
        )
    return {
        "direction": inp.direction,
        "risk_amount": round(risk_amount, 2),
        "quantity": qty,
        "notional": round(notional, 2),
        "margin_required": round(notional / lev, 2),
        "leverage_used_for_estimates": lev,
        "min_leverage_for_size": round(min_leverage, 2),
        "stop_distance_pct": round(abs(inp.entry - inp.stop) / inp.entry * 100, 3),
        "max_loss_at_stop": round(qty * loss_per_unit, 2),
        "fees_round_trip_est": round(qty * fee * (eff_entry + eff_stop), 2),
        "funding_cost_est": round(qty * funding_per_unit, 2),
        "liquidation_price_est": round(liq, 8),
        "stop_before_liquidation": stop_before_liq,
        "take_profits": tps,
        "warnings": warnings,
        "notes": [
            "Taille calculée pour perdre au maximum le risque choisi au stop (frais, slippage et funding inclus).",
            "Le levier ne change pas le risque au stop, seulement la marge immobilisée et la distance de liquidation.",
            "Prix de liquidation = estimation en marge isolée; vérifier la valeur exacte sur l'exchange.",
        ],
    }
