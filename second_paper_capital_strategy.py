"""Second-account high-capital-utilization PAPER strategy planner.

Offline only. No broker network requests or order submission.
Profits are not guaranteed. Limits are planning limits; gaps can exceed stops.
"""
from dataclasses import dataclass
from decimal import Decimal, ROUND_CEILING, ROUND_DOWN, InvalidOperation

@dataclass(frozen=True)
class Policy:
    capital_deployment: Decimal = Decimal("0.80")
    max_deployment: Decimal = Decimal("0.90")
    max_positions: int = 3
    target_pct: Decimal = Decimal("0.0075")
    stop_pct: Decimal = Decimal("0.005")
    max_trade_equity_risk: Decimal = Decimal("0.005")
    max_daily_loss_pct: Decimal = Decimal("0.02")
    max_spread_pct: Decimal = Decimal("0.0015")
    min_price: Decimal = Decimal("5")
    min_daily_dollar_volume: Decimal = Decimal("10000000")


def d(value):
    try:
        n = Decimal(str(value))
        return n if n.is_finite() else None
    except (InvalidOperation, TypeError, ValueError):
        return None


def plan(*, equity, cash, price, spread_pct, avg_dollar_volume,
         existing_exposure=0, positions_open=0, realized_daily_pnl=0,
         second_account_verified=False, quote_fresh=False, policy=Policy()):
    """Propose a limit entry and exits; never make the proposal executable."""
    base = {"mode": "SECOND_ACCOUNT_PAPER_DRY_RUN",
            "execution_enabled": False, "orders_submitted": 0,
            "ready_to_submit": False}
    if not second_account_verified:
        return {**base, "status": "BLOCKED_ACCOUNT_SEPARATION_UNVERIFIED"}
    if not quote_fresh:
        return {**base, "status": "BLOCKED_STALE_QUOTE"}
    vals = [d(v) for v in (equity, cash, price, spread_pct, avg_dollar_volume,
                           existing_exposure, realized_daily_pnl)]
    if any(v is None for v in vals) or not isinstance(positions_open, int):
        return {**base, "status": "BLOCKED_INVALID_DATA"}
    eq, available, px, spread, liquidity, exposure, pnl = vals
    if eq <= 0 or available < 0 or px <= 0 or exposure < 0 or positions_open < 0:
        return {**base, "status": "BLOCKED_INVALID_DATA"}
    if pnl <= -eq * policy.max_daily_loss_pct:
        return {**base, "status": "BLOCKED_DAILY_LOSS_LIMIT"}
    if positions_open >= policy.max_positions:
        return {**base, "status": "BLOCKED_POSITION_CAP"}
    if px < policy.min_price or liquidity < policy.min_daily_dollar_volume:
        return {**base, "status": "BLOCKED_LIQUIDITY"}
    if spread < 0 or spread > policy.max_spread_pct:
        return {**base, "status": "BLOCKED_SPREAD"}
    if not (Decimal("0") < policy.capital_deployment <= policy.max_deployment < 1
            and 0 < policy.stop_pct < 1 and 0 < policy.target_pct < 1):
        return {**base, "status": "BLOCKED_INVALID_POLICY"}
    remaining = max(Decimal("0"), eq * policy.max_deployment - exposure)
    desired = max(Decimal("0"), eq * policy.capital_deployment - exposure)
    # Position sizing is constrained by desired deployment, available cash,
    # per-trade loss budget and remaining maximum portfolio exposure.
    budget = min(desired, remaining, available, eq * policy.max_trade_equity_risk / policy.stop_pct)
    qty = int((budget / px).to_integral_value(rounding=ROUND_DOWN))
    if qty < 1:
        return {**base, "status": "BLOCKED_INSUFFICIENT_CAPITAL"}
    cent = Decimal("0.01")
    # Round exits upward to preserve the planned reward-to-risk and risk cap.
    target = (px * (1 + policy.target_pct)).quantize(cent, rounding=ROUND_CEILING)
    stop = (px * (1 - policy.stop_pct)).quantize(cent, rounding=ROUND_CEILING)
    if stop <= 0 or stop >= px or target <= px:
        return {**base, "status": "BLOCKED_PRICE_PRECISION"}
    return {**base, "status": "REVIEW_ONLY_CANDIDATE",
            "quantity": qty, "estimated_notional": str(px * qty),
            "entry_limit": str(px), "target_limit": str(target),
            "stop_price": str(stop),
            "planned_risk_dollars": str((px - stop) * qty),
            "planned_gross_profit_dollars": str((target - px) * qty),
            "note": "No guaranteed profit; spreads, gaps, slippage and restrictions can alter realized results."}
