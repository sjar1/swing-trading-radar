"""PAPER swing options planning only. NO broker connections or order submission.

This module is deliberately disconnected from alpaca_paper.py and all workflows.
All risk amounts are conservative estimates, not guarantees of execution losses.
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_DOWN

OPTIONS_ORDERS_ENABLED = False
MAX_OPTIONS_ALLOCATION = Decimal("0.10")
MAX_SINGLE_TRADE_RISK = Decimal("0.01")
MAX_AGGREGATE_PORTFOLIO_RISK = Decimal("0.06")
MIN_DTE = 30
MAX_DTE = 60
CONTRACT_MULTIPLIER = 100
ALLOWED_STRATEGIES = frozenset({"long_call", "long_put", "bull_call_debit_spread"})


@dataclass(frozen=True)
class OptionsProposal:
    strategy: str
    underlying: str
    expiry: date
    contracts: int
    net_debit_per_share: Decimal
    # Include existing option premium/debits and all reserved option capital.
    existing_options_committed: Decimal = Decimal("0")
    # Includes existing stocks, option positions and outstanding entry reservations.
    existing_total_risk_reserved: Decimal = Decimal("0")


def _money(value):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError("Invalid monetary input") from exc
    if not result.is_finite() or result < 0:
        raise ValueError("Monetary values must be finite and nonnegative")
    return result


def assess_proposal(proposal: OptionsProposal, equity, as_of=None):
    """Return a read-only eligibility assessment; never place an order.

    A debit spread's net debit is its theoretical max loss before fees.
    For long options, the entire premium is at risk. Fees/slippage are excluded;
    callers must reserve them separately before any future execution design.
    """
    if OPTIONS_ORDERS_ENABLED:
        raise RuntimeError("Options module must remain disabled")
    if as_of is None:
        as_of = date.today()
    if not isinstance(as_of, date):
        raise ValueError("as_of must be a date")
    if proposal.strategy not in ALLOWED_STRATEGIES:
        raise ValueError("Unsupported or undefined-risk options strategy")
    if not isinstance(proposal.contracts, int) or isinstance(proposal.contracts, bool) or proposal.contracts < 1:
        raise ValueError("contracts must be a positive integer")
    if not isinstance(proposal.expiry, date):
        raise ValueError("expiry must be a date")
    if not proposal.underlying or not proposal.underlying.isalpha() or len(proposal.underlying) > 6:
        raise ValueError("Invalid underlying symbol")
    dte = (proposal.expiry - as_of).days
    equity = _money(equity)
    if equity <= 0:
        raise ValueError("Equity must be positive")
    debit = _money(proposal.net_debit_per_share)
    if debit <= 0:
        raise ValueError("Net debit must be positive")
    committed = _money(proposal.existing_options_committed)
    reserved = _money(proposal.existing_total_risk_reserved)
    max_loss = debit * CONTRACT_MULTIPLIER * proposal.contracts
    options_cap = equity * MAX_OPTIONS_ALLOCATION
    trade_risk_cap = equity * MAX_SINGLE_TRADE_RISK
    total_risk_cap = equity * MAX_AGGREGATE_PORTFOLIO_RISK
    reasons = []
    if not MIN_DTE <= dte <= MAX_DTE:
        reasons.append("expiry_outside_30_to_60_dte")
    if committed + max_loss > options_cap:
        reasons.append("options_10_percent_allocation_exceeded")
    if max_loss > trade_risk_cap:
        reasons.append("single_trade_1_percent_risk_exceeded")
    if reserved + max_loss > total_risk_cap:
        reasons.append("aggregate_6_percent_risk_exceeded")
    return {
        "mode": "PAPER_OPTIONS_PLANNING_ONLY",
        "order_submission_enabled": False,
        "eligible_for_further_review": not reasons,
        "reasons": reasons,
        "strategy": proposal.strategy,
        "underlying": proposal.underlying.upper(),
        "dte": dte,
        "contracts": proposal.contracts,
        "theoretical_max_loss_excluding_fees": str(max_loss),
        "options_allocation_cap": str(options_cap),
        "single_trade_risk_cap": str(trade_risk_cap),
        "aggregate_portfolio_risk_cap": str(total_risk_cap),
        "warning": "Planning only; verify option approval, quotes, liquidity, fills, fees, exercise/assignment, and exit controls before any orders.",
    }
