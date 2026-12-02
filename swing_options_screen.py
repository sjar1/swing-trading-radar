"""Read-only options contract screening for swing PAPER planning.

No Alpaca credentials, network calls, order submission, or order modification.
All market observations must be supplied by a separate verified data source.
"""
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from swing_options_planner import OptionsProposal, assess_proposal
from swing_options_oi_parser import parse_open_interest

MAX_SPREAD_PCT = Decimal("0.12")
MIN_OPEN_INTEREST = 100
MIN_VOLUME = 10
MAX_QUOTE_AGE_SECONDS = 120


def _decimal(value):
    try:
        d = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError("Invalid quote numeric value") from exc
    if not d.is_finite() or d < 0:
        raise ValueError("Quote values must be finite and nonnegative")
    return d


@dataclass(frozen=True)
class OptionLegQuote:
    symbol: str
    expiry: date
    right: str  # call or put
    strike: Decimal
    bid: Decimal
    ask: Decimal
    open_interest: int
    volume: int
    observed_at: datetime


def assess_contract(leg: OptionLegQuote, as_of: datetime):
    """Conservative liquidity and freshness checks, not a trading signal."""
    reasons = []
    if as_of.tzinfo is None or leg.observed_at.tzinfo is None:
        raise ValueError("Both timestamps must be timezone-aware")
    if leg.right not in ("call", "put"):
        reasons.append("unsupported_right")
    if not leg.symbol or not leg.symbol.isalpha() or len(leg.symbol) > 6:
        reasons.append("invalid_underlying")
    if not isinstance(leg.expiry, date):
        reasons.append("invalid_expiry")
    bid, ask, strike = _decimal(leg.bid), _decimal(leg.ask), _decimal(leg.strike)
    if strike <= 0 or ask <= 0 or bid <= 0 or bid > ask:
        reasons.append("invalid_or_non_executable_quote")
    else:
        spread_pct = (ask - bid) / ((ask + bid) / 2)
        if spread_pct > MAX_SPREAD_PCT:
            reasons.append("wide_bid_ask_spread")
    oi = parse_open_interest(leg.open_interest)
    if oi is None or oi < MIN_OPEN_INTEREST:
        reasons.append("low_open_interest")
    if not isinstance(leg.volume, int) or leg.volume < MIN_VOLUME:
        reasons.append("low_volume")
    age = (as_of - leg.observed_at).total_seconds()
    if age < 0 or age > MAX_QUOTE_AGE_SECONDS:
        reasons.append("stale_or_future_quote")
    return {"eligible_for_further_review": not reasons, "reasons": reasons}


def assess_long_option(proposal: OptionsProposal, quote: OptionLegQuote, equity, as_of: datetime):
    """Check one long call/put, conservatively using the ask plus fee reserve.

    Does not price multi-leg spreads; their net debit and execution need separate
    atomic multi-leg broker support and explicit testing before being assessed.
    """
    if proposal.strategy not in ("long_call", "long_put"):
        raise ValueError("Only single-leg long options are supported by this screener")
    if as_of.tzinfo is None:
        raise ValueError("as_of must be timezone-aware")
    if proposal.underlying.upper() != quote.symbol.upper() or proposal.expiry != quote.expiry:
        raise ValueError("Quote does not match proposal")
    expected_right = "call" if proposal.strategy == "long_call" else "put"
    if quote.right != expected_right:
        raise ValueError("Quote right does not match strategy")
    liquidity = assess_contract(quote, as_of)
    # Require proposed cost to cover the ask; no unpriced 'free' execution.
    if _decimal(proposal.net_debit_per_share) < _decimal(quote.ask):
        liquidity["reasons"].append("proposed_debit_below_ask")
        liquidity["eligible_for_further_review"] = False
    risk = assess_proposal(proposal, equity, as_of.date())
    return {
        "mode": "PAPER_OPTIONS_REVIEW_ONLY",
        "order_submission_enabled": False,
        "eligible_for_further_review": liquidity["eligible_for_further_review"] and risk["eligible_for_further_review"],
        "reasons": liquidity["reasons"] + risk["reasons"],
        "risk": risk,
        "note": "Fees, slippage and pending orders must be included in reservations before any future execution.",
    }
