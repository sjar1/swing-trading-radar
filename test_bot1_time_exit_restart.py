"""Offline restart rehearsal for Bot 1 PAPER time exits.

SQLite and a fake broker exercise the intent/reconciliation contract. This
module has no production broker transport or scheduled order entry point.
"""
from dataclasses import replace
import hashlib
from pathlib import Path
import sqlite3
import tempfile
import unittest

from bot1_time_exit_lifecycle_simulation import Snapshot, next_action


class Journal:
    def __init__(self, path):
        self.path = path
        with sqlite3.connect(path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS intents (
                session TEXT NOT NULL, symbol TEXT NOT NULL, action TEXT NOT NULL,
                client_id TEXT NOT NULL UNIQUE, quantity INTEGER NOT NULL,
                PRIMARY KEY(session, symbol, action)
            )""")

    def reserve(self, session, symbol, action, quantity):
        digest = hashlib.sha256(f"{session}/{symbol}/{action}".encode()).hexdigest()[:24]
        client_id = f"bot1-age-{digest}"
        with sqlite3.connect(self.path) as db:
            saved = db.execute(
                "INSERT OR IGNORE INTO intents VALUES (?, ?, ?, ?, ?)",
                (session, symbol, action, client_id, quantity),
            )
            return client_id, saved.rowcount == 1


class FakeBroker:
    def __init__(self, snapshot):
        self.snapshot = snapshot
        self.requests = []
        self.timeout_after_acceptance = False

    def read(self):
        return self.snapshot

    def mutate(self, action, client_id, quantity):
        self.requests.append((action, client_id, quantity))
        if self.timeout_after_acceptance:
            raise TimeoutError("simulated response lost after receipt")


def step(broker, journal, session, symbol, *, simulate_mutations=False):
    """Record an intent before the fake broker sees it. Never resend on ambiguity."""
    action, quantity = next_action(broker.read())
    if action not in {"cancel_verified_exits", "submit_one_close", "restore_remaining_protection"}:
        return action
    if not simulate_mutations:
        return f"preview:{action}"
    client_id, is_new = journal.reserve(session, symbol, action, quantity)
    if not is_new:
        return f"reconcile_prior:{action}"
    try:
        broker.mutate(action, client_id, quantity)
    except TimeoutError:
        return f"reconcile_prior:{action}"
    return f"simulated:{action}"


class RestartRehearsal(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "intents.db"
        self.journal = Journal(self.path)
        self.session = "2026-12-14"
        self.symbol = "TEST"

    def call(self, broker, journal=None, enabled=True):
        return step(broker, journal or self.journal, self.session, self.symbol,
                    simulate_mutations=enabled)

    def test_default_preview_sends_no_mutations(self):
        broker = FakeBroker(Snapshot())
        self.assertEqual(self.call(broker, enabled=False), "preview:cancel_verified_exits")
        self.assertEqual(broker.requests, [])
        self.assertEqual(self.call(broker), "simulated:cancel_verified_exits")

    def test_restart_after_cancel_request_waits_for_confirmation(self):
        broker = FakeBroker(Snapshot())
        self.assertEqual(self.call(broker), "simulated:cancel_verified_exits")
        reopened = Journal(self.path)
        self.assertEqual(self.call(broker, reopened), "reconcile_prior:cancel_verified_exits")
        broker.snapshot = replace(broker.snapshot, exits="pending_cancel")
        self.assertEqual(self.call(broker, reopened), "reconcile_exits")
        broker.snapshot = replace(broker.snapshot, exits="canceled", available_shares=40)
        self.assertEqual(self.call(broker, reopened), "simulated:submit_one_close")
        self.assertEqual([request[0] for request in broker.requests],
                         ["cancel_verified_exits", "submit_one_close"])

    def test_crash_between_journal_commit_and_broker_call_blocks_retry(self):
        broker = FakeBroker(Snapshot(exits="canceled", available_shares=40))
        self.journal.reserve(self.session, self.symbol, "submit_one_close", 40)
        self.assertEqual(self.call(broker, Journal(self.path)), "reconcile_prior:submit_one_close")
        self.assertEqual(broker.requests, [])

    def test_lost_close_acknowledgment_does_not_duplicate_sale(self):
        broker = FakeBroker(Snapshot(exits="canceled", available_shares=40))
        broker.timeout_after_acceptance = True
        self.assertEqual(self.call(broker), "reconcile_prior:submit_one_close")
        self.assertEqual(self.call(broker, Journal(self.path)), "reconcile_prior:submit_one_close")
        broker.snapshot = replace(broker.snapshot, close="partial", held_shares=12, available_shares=0)
        self.assertEqual(self.call(broker), "reconcile_close")
        self.assertEqual(len(broker.requests), 1)

    def test_terminal_partial_fill_restores_only_remainder_once(self):
        broker = FakeBroker(Snapshot(exits="canceled", close="expired",
                                     held_shares=12, available_shares=12))
        self.assertEqual(self.call(broker), "simulated:restore_remaining_protection")
        self.assertEqual(self.call(broker, Journal(self.path)),
                         "reconcile_prior:restore_remaining_protection")
        self.assertEqual([(a, qty) for a, _, qty in broker.requests],
                         [("restore_remaining_protection", 12)])

    def test_restart_with_unverified_inventory_blocks_mutations(self):
        broker = FakeBroker(Snapshot(inventory_verified=False))
        self.assertEqual(self.call(broker, Journal(self.path)), "block_unverified_state")
        self.assertFalse(broker.requests)


if __name__ == "__main__":
    unittest.main(verbosity=2)
