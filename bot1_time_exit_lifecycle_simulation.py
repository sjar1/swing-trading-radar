"""Offline three-session exit lifecycle rehearsal. No broker client or order transport."""
from dataclasses import dataclass, replace
import unittest


@dataclass(frozen=True)
class Snapshot:
    expected_shares: int = 40
    held_shares: int = 40
    available_shares: int = 0
    precheck_passed: bool = True
    inventory_verified: bool = True
    restoration_verified: bool = True
    exits: str = "working"  # working, pending_cancel, canceled, partial_stop, unknown
    competing_sell: bool = False
    pending_buy: bool = False
    close: str = "none"  # none, unknown, working, partial, filled, rejected, canceled, expired
    session_reserved: bool = True


def next_action(snapshot):
    """Return a simulated action and quantity from reconciled broker observations."""
    s = snapshot
    if (not s.session_reserved or not s.inventory_verified or
            not 0 <= s.available_shares <= s.held_shares <= s.expected_shares):
        return "block_unverified_state", 0
    if s.close in {"unknown", "working", "partial"}:
        return "reconcile_close", 0
    if s.exits in {"unknown", "pending_cancel"}:
        return "reconcile_exits", 0
    if s.held_shares == 0:
        if s.exits not in {"canceled", "partial_stop"} or s.competing_sell:
            return "reconcile_residual_orders", 0
        return "flat", 0
    if s.pending_buy or s.competing_sell:
        return "block_conflicting_order", 0
    if s.close == "filled":
        return "block_position_mismatch", 0
    if s.close in {"rejected", "canceled", "expired"} or s.exits == "partial_stop" or (
            s.exits == "canceled" and (
                not s.precheck_passed or s.held_shares != s.expected_shares)):
        if (s.exits in {"canceled", "partial_stop"} and s.restoration_verified
                and s.available_shares == s.held_shares):
            return "restore_remaining_protection", s.held_shares
        return "escalate_unverified_protection", 0
    if s.close != "none" or not s.precheck_passed or s.held_shares != s.expected_shares:
        return "block_unverified_state", 0
    if s.exits == "working":
        return "cancel_verified_exits", 0
    if s.exits == "canceled" and s.available_shares == s.held_shares:
        return "submit_one_close", s.held_shares
    return "block_unverified_state", 0


class TimeExitRehearsal(unittest.TestCase):
    def check(self, action, quantity=0, **observations):
        self.assertEqual(next_action(replace(Snapshot(), **observations)), (action, quantity))

    def test_cancel_verified_exits(self):
        self.check("cancel_verified_exits")

    def test_wait_for_final_cancellation(self):
        self.check("reconcile_exits", exits="pending_cancel")
        self.check("reconcile_exits", exits="unknown")

    def test_submit_only_with_all_shares_available(self):
        self.check("submit_one_close", 40, exits="canceled", available_shares=40)
        self.check("block_unverified_state", exits="canceled", available_shares=38)

    def test_stop_fills_during_cancel(self):
        self.check("flat", exits="partial_stop", held_shares=0)
        self.check("restore_remaining_protection", 12, exits="partial_stop",
                   held_shares=12, available_shares=12)

    def test_pending_buy_or_sell_blocks(self):
        self.check("block_conflicting_order", pending_buy=True)
        self.check("block_conflicting_order", competing_sell=True)

    def test_partial_close_does_not_send_another_sell(self):
        self.check("reconcile_close", close="partial", exits="canceled", held_shares=12)

    def test_unknown_submission_reconciles_before_any_write(self):
        self.check("reconcile_close", close="unknown", exits="canceled", available_shares=40)

    def test_rejected_close_restores_full_protection(self):
        self.check("restore_remaining_protection", 40, close="rejected",
                   exits="canceled", available_shares=40)

    def test_terminal_partial_close_restores_only_residual(self):
        self.check("restore_remaining_protection", 12, close="expired",
                   exits="canceled", held_shares=12, available_shares=12)

    def test_failed_restore_conditions_escalate(self):
        self.check("escalate_unverified_protection", close="rejected",
                   exits="canceled", available_shares=40, restoration_verified=False)

    def test_material_change_after_cancel_restores_protection(self):
        self.check("restore_remaining_protection", 40, exits="canceled",
                   available_shares=40, precheck_passed=False)

    def test_flat_requires_no_residual_orders(self):
        self.check("flat", close="filled", held_shares=0, exits="canceled")
        self.check("reconcile_residual_orders", close="filled", held_shares=0, exits="working")

    def test_no_broker_action_without_reservation_or_verified_inventory(self):
        self.check("block_unverified_state", session_reserved=False)
        self.check("block_unverified_state", inventory_verified=False)


if __name__ == "__main__":
    unittest.main(verbosity=2)
