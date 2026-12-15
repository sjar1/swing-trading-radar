"""Offline safety tests for read-only durable order recovery."""
import unittest
from intraday_single_order_recovery_review import decide_recovery,RecoveryBlocked

CID="intraday-test-one"
ORDER={"id":"broker-one","client_order_id":CID,"status":"accepted"}

def review(**overrides):
    args=dict(client_order_id=CID,durable_state="unknown",
              durable_broker_id=None,broker_orders=[ORDER],
              account_verified=True,history_complete=True)
    args.update(overrides)
    return decide_recovery(**args)

class RecoveryReviewTests(unittest.TestCase):
    def test_unknown_with_order_requires_manual_review(self):
        r=review()
        self.assertTrue(r["manual_review_required"])
        self.assertFalse(r["retry_submission"])
        self.assertEqual(r["broker_writes"],0)
        self.assertEqual(r["database_writes"],0)
    def test_unknown_without_order_still_never_retries(self):
        r=review(broker_orders=[])
        self.assertFalse(r["retry_submission"])
        self.assertTrue(r["manual_review_required"])
    def test_reserved_without_order_only_suggests_mark_unknown(self):
        r=review(durable_state="reserved",broker_orders=[])
        self.assertEqual(r["suggested_action"],"mark_unknown_before_any_submission")
        self.assertFalse(r["execution_enabled"])
    def test_reserved_with_broker_order_blocks(self):
        with self.assertRaisesRegex(RecoveryBlocked,"unsubmitted_intent"):
            review(durable_state="reserved")
    def test_missing_submitted_order_blocks(self):
        with self.assertRaisesRegex(RecoveryBlocked,"persisted_order_missing"):
            review(durable_state="submitted",broker_orders=[])
    def test_broker_id_mismatch_blocks(self):
        with self.assertRaisesRegex(RecoveryBlocked,"broker_order_identity_mismatch"):
            review(durable_broker_id="other")
    def test_duplicate_client_id_blocks(self):
        with self.assertRaisesRegex(RecoveryBlocked,"duplicate_client_order_id"):
            review(broker_orders=[ORDER,{**ORDER,"id":"broker-two"}])
    def test_duplicate_broker_id_blocks(self):
        with self.assertRaisesRegex(RecoveryBlocked,"duplicate_broker_order"):
            review(broker_orders=[ORDER,ORDER])
    def test_incomplete_history_blocks(self):
        with self.assertRaisesRegex(RecoveryBlocked,"incomplete_broker_evidence"):
            review(history_complete=False)
    def test_identity_unverified_blocks(self):
        with self.assertRaisesRegex(RecoveryBlocked,"incomplete_broker_evidence"):
            review(account_verified=False)
    def test_invalid_status_blocks(self):
        with self.assertRaisesRegex(RecoveryBlocked,"unknown_broker_status"):
            review(broker_orders=[{**ORDER,"status":"mystery"}])
    def test_filled_order_observation_only(self):
        r=review(durable_state="filled",durable_broker_id="broker-one",
                 broker_orders=[{**ORDER,"status":"filled"}])
        self.assertEqual(r["suggested_action"],"do_not_resubmit")
        self.assertFalse(r["flatten_executor_verified"])
if __name__=="__main__":unittest.main()
