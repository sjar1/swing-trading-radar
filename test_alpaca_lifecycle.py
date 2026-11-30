import json
import unittest
from unittest.mock import patch
import pandas as pd
from alpaca_paper import position_lifecycle_audit, legacy_stop_plan, atr_stop_recommendation, protective_order_dry_run, ford_execution_readiness, ford_broker_reconciliation, submit_authorized_ford_paper_stop


class LifecycleAuditTests(unittest.TestCase):
    def test_legacy_plan_requires_original_stop(self):
        p = {"symbol": "F", "qty": "14", "avg_entry_price": "11.32"}
        result = legacy_stop_plan(p, 10000)
        self.assertEqual(result["status"], "original_stop_reference_required")
        self.assertFalse(result["order_submitted"])

    def test_legacy_plan_caps_entry_risk(self):
        p = {"symbol": "F", "qty": "14", "avg_entry_price": "11.32"}
        self.assertEqual(legacy_stop_plan(p, 10000, 10)["status"], "within_entry_risk_budget")
        self.assertEqual(legacy_stop_plan(p, 100, 10)["status"], "exceeds_entry_risk_budget")
        self.assertEqual(legacy_stop_plan(p, 10000, 12)["status"], "invalid_stop_reference")

    def test_atr_recommendation_is_read_only(self):
        dates = pd.date_range("2026-01-01", periods=90, freq="B")
        close = pd.Series([20 + i * .03 for i in range(90)], index=dates)
        history = pd.DataFrame({"Open": close, "High": close + .4,
            "Low": close - .4, "Close": close, "Volume": 1000000}, index=dates)
        p = {"symbol": "F", "qty": "14", "avg_entry_price": "20"}
        plan = atr_stop_recommendation(p, 10000, history)
        self.assertEqual(plan["action"], "review_only")
        self.assertFalse(plan["order_submitted"])
        self.assertGreater(plan["suggested_stop"], 0)
        self.assertEqual(plan["method"], "2x_ATR14")

    def test_atr_missing_data_never_trades(self):
        p = {"symbol": "F", "qty": "14", "avg_entry_price": "20"}
        plan = atr_stop_recommendation(p, 10000, None)
        self.assertEqual(plan["status"], "insufficient_market_history")
        self.assertFalse(plan["order_submitted"])

    def test_dry_run_candidate_does_not_submit(self):
        positions = [{"symbol": "F", "qty": "14"}]
        rec = [{"ticker": "F", "status": "within_entry_risk_budget",
                "suggested_stop": 11.62, "reference_price": 12.33}]
        result = protective_order_dry_run(positions, [], rec)[0]
        self.assertEqual(result["status"], "candidate_requires_manual_approval")
        self.assertEqual(result["proposed_order"]["qty"], "14")
        self.assertFalse(result["order_submitted"])

    def test_dry_run_detects_nested_sell_conflict(self):
        positions = [{"symbol": "F", "qty": "14"}]
        rec = [{"ticker": "F", "status": "within_entry_risk_budget",
                "suggested_stop": 11.62, "reference_price": 12.33}]
        orders = [{"symbol": "F", "side": "buy", "legs": [
            {"symbol": "F", "side": "sell", "type": "stop"}]}]
        result = protective_order_dry_run(positions, orders, rec)[0]
        self.assertEqual(result["status"], "existing_sell_order_review_required")
        self.assertNotIn("proposed_order", result)

    def test_dry_run_blocks_over_budget(self):
        positions = [{"symbol": "GRAB", "qty": "258"}]
        rec = [{"ticker": "GRAB", "status": "exceeds_entry_risk_budget"}]
        result = protective_order_dry_run(positions, [], rec)[0]
        self.assertEqual(result["status"], "risk_or_market_data_review_required")
        self.assertNotIn("proposed_order", result)

    def test_ford_readiness_never_enables_execution(self):
        p = [{"symbol": "F", "qty": "14"}]
        candidate = [{"ticker": "F", "status": "candidate_requires_manual_approval",
                      "proposed_order": {"qty": "14", "stop_price": "11.62"}}]
        result = ford_execution_readiness(p, [], candidate, "ACTIVE", True)
        self.assertEqual(result["status"], "preliminary_checks_passed")
        self.assertFalse(result["execution_enabled"])
        self.assertFalse(result["order_submitted"])

    def test_ford_readiness_blocks_changed_quantity_and_sell_orders(self):
        p = [{"symbol": "F", "qty": "13"}]
        candidate = [{"ticker": "F", "status": "candidate_requires_manual_approval",
                      "proposed_order": {"qty": "14", "stop_price": "11.62"}}]
        self.assertEqual(ford_execution_readiness(p, [], candidate, "ACTIVE", True)["status"], "quantity_or_stop_invalid")
        p[0]["qty"] = "14"
        sells = [{"symbol": "F", "side": "sell"}]
        self.assertEqual(ford_execution_readiness(p, sells, candidate, "ACTIVE", True)["status"], "sell_order_conflict")

    def test_broker_reconciliation_blocks_incomplete_history(self):
        ready = {"status": "preliminary_checks_passed", "stop_price": 11.62}
        with patch("alpaca_paper.request", return_value=[{}] * 500):
            result = ford_broker_reconciliation(ready, {"qty": "14"})
        self.assertEqual(result["status"], "order_history_pagination_ambiguous")
        self.assertFalse(result["execution_enabled"])

    def test_broker_reconciliation_blocks_active_sell(self):
        ready = {"status": "preliminary_checks_passed", "stop_price": 11.62}
        orders = [{"id": "existing-sell-1", "created_at": "2026-11-30T10:00:00Z", "symbol": "F", "side": "sell", "status": "new"}]
        with patch("alpaca_paper.request", return_value=orders):
            result = ford_broker_reconciliation(ready, {"qty": "14"})
        self.assertEqual(result["status"], "historical_sell_order_conflict")
        self.assertFalse(result["order_submitted"])

    def test_stale_quote_reports_age_without_enabling_execution(self):
        from datetime import datetime, timezone
        ready = {"status": "preliminary_checks_passed", "stop_price": 11.62}
        now = datetime(2026, 11, 30, 15, 0, tzinfo=timezone.utc)
        def mock_request(method, path):
            if "/v2/orders?" in path:
                return []
            if path == "/v2/positions/F":
                return {"qty": "14"}
            raise AssertionError(path)
        with patch("alpaca_paper.request", side_effect=mock_request), patch(
            "alpaca_paper.market_data_request",
            return_value={"quote": {"t": "2026-11-30T14:55:00Z", "bp": 12.2, "ap": 12.3}}
        ):
            result = ford_broker_reconciliation(ready, {"qty": "14"}, now=now)
        self.assertEqual(result["status"], "quote_stale")
        self.assertEqual(result["quote_age_seconds"], 300.0)
        self.assertFalse(result["execution_enabled"])

    def test_paginated_history_detects_conflict_on_second_page(self):
        ready = {"status": "preliminary_checks_passed", "stop_price": 11.62}
        first = [{"id": str(i), "created_at": "2026-11-30T10:00:00Z",
                  "symbol": "OTHER", "side": "buy"} for i in range(500)]
        first[-1]["created_at"] = "2026-11-29T10:00:00Z"
        second = [{"id": "later", "created_at": "2026-11-28T10:00:00Z",
                   "symbol": "F", "side": "sell", "status": "new"}]
        with patch("alpaca_paper.request", side_effect=[first, second]) as mocked:
            result = ford_broker_reconciliation(ready, {"qty": "14"})
        self.assertEqual(result["status"], "historical_sell_order_conflict")
        self.assertEqual(mocked.call_count, 2)
        self.assertFalse(result["order_submitted"])

    def test_ford_stop_requires_exact_authorization(self):
        ready = {"status": "preliminary_checks_passed", "quantity": 14, "stop_price": 11.62}
        broker = {"status": "broker_checks_passed_read_only"}
        with patch.dict("os.environ", {"FORD_PAPER_STOP_AUTHORIZED": ""}), patch("alpaca_paper.request") as req:
            result = submit_authorized_ford_paper_stop(ready, broker)
        self.assertEqual(result["status"], "authorization_not_enabled")
        req.assert_not_called()

    def test_ford_stop_rechecks_and_submits_only_paper(self):
        ready = {"status": "preliminary_checks_passed", "quantity": 14, "stop_price": 11.62}
        broker = {"status": "broker_checks_passed_read_only"}
        def mock_request(method, path, payload=None):
            if path == "/v2/clock": return {"is_open": True}
            if path == "/v2/account": return {"status": "ACTIVE"}
            if path.startswith("/v2/orders?status=open"): return []
            if method == "POST":
                self.assertEqual(path, "/v2/orders")
                self.assertEqual(payload["symbol"], "F")
                self.assertEqual(payload["qty"], "14")
                self.assertEqual(payload["stop_price"], "11.62")
                return {"id": "paper-stop-test"}
            raise AssertionError(path)
        with patch.dict("os.environ", {"FORD_PAPER_STOP_AUTHORIZED": "YES_14_SHARES_AT_11_62"}), patch(
            "alpaca_paper.ford_broker_reconciliation", return_value={
                "status": "broker_checks_passed_read_only", "verified_quantity": 14,
                "proposed_client_order_id": "radar-protect-f-20261130"
            }), patch("alpaca_paper.request", side_effect=mock_request):
            result = submit_authorized_ford_paper_stop(ready, broker)
        self.assertTrue(result["order_submitted"])
        self.assertEqual(result["order_id"], "paper-stop-test")

    def test_missing_protection_is_review_only(self):
        positions = [{"symbol": "F"}]
        findings = position_lifecycle_audit(positions, [])
        self.assertEqual(findings[0]["review_reason"], "no_visible_protective_stop")
        self.assertEqual(findings[0]["action"], "review_only")

    def test_stop_is_detected(self):
        positions = [{"symbol": "F"}]
        orders = [{"symbol": "F", "side": "sell", "type": "stop", "stop_price": "10"}]
        findings = position_lifecycle_audit(positions, orders)
        self.assertTrue(findings[0]["protective_sell_order_visible"])
        self.assertEqual(findings[0]["review_reason"], "none")

    def test_buy_is_not_protective(self):
        findings = position_lifecycle_audit([{"symbol": "F"}],
            [{"symbol": "F", "side": "buy", "type": "limit"}])
        self.assertFalse(findings[0]["protective_sell_order_visible"])



class ConservativeRiskLedgerTests(unittest.TestCase):
    def test_unprotected_holdings_reserve_full_budget(self):
        from alpaca_paper import conservative_open_risk
        positions = [{"symbol": "GRAB", "qty": "100", "avg_entry_price": "10",
                      "market_value": "1100"}]
        ledger = conservative_open_risk(positions, [], 10000)
        self.assertEqual(ledger["total"], 100)
        self.assertEqual(ledger["positions"][0]["source"], "full_budget_reserved_unverified_stop")

    def test_fully_covered_stop_uses_conservative_downside(self):
        from alpaca_paper import conservative_open_risk
        positions = [{"symbol": "F", "qty": "10", "avg_entry_price": "10",
                      "market_value": "110"}]
        orders = [{"symbol": "F", "side": "sell", "type": "stop",
                   "stop_price": "9", "qty": "10"}]
        ledger = conservative_open_risk(positions, orders, 10000)
        self.assertEqual(ledger["total"], 20)
        self.assertEqual(ledger["positions"][0]["source"], "broker_visible_full_quantity_stop")

    def test_partial_stop_never_releases_budget(self):
        from alpaca_paper import conservative_open_risk
        positions = [{"symbol": "F", "qty": "10", "avg_entry_price": "10",
                      "market_value": "110"}]
        orders = [{"symbol": "F", "side": "sell", "type": "stop",
                   "stop_price": "9", "qty": "9"}]
        self.assertEqual(conservative_open_risk(positions, orders, 10000)["total"], 100)

    def test_pending_buy_reserves_full_budget(self):
        from alpaca_paper import conservative_open_risk
        orders = [{"symbol": "ABC", "side": "buy", "type": "limit", "qty": "10"}]
        self.assertEqual(conservative_open_risk([], orders, 10000)["total"], 100)


class IntradayReservationTests(unittest.TestCase):
    def test_fresh_separate_accounts_release_reservation(self):
        import tempfile
        from pathlib import Path
        from datetime import datetime, timezone
        from alpaca_paper import intraday_slot_reservation
        now = datetime(2026, 11, 30, 16, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "audit.json"
            path.write_text(json.dumps({"generated_at": now.isoformat(), "mode": "PAPER_READ_ONLY",
                "status": "verified_read_only", "account_relationship": "separate"}))
            result = intraday_slot_reservation(path, now)
        self.assertEqual(result["reserved_slots"], 0)
        self.assertTrue(result["account_separation_verified"])

    def test_shared_or_stale_audit_preserves_reservation(self):
        import tempfile
        from pathlib import Path
        from datetime import datetime, timezone, timedelta
        from alpaca_paper import intraday_slot_reservation
        now = datetime(2026, 11, 30, 16, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "audit.json"
            for relationship, stamp in [("shared", now), ("separate", now-timedelta(days=3))]:
                path.write_text(json.dumps({"generated_at": stamp.isoformat(), "mode": "PAPER_READ_ONLY",
                    "status": "verified_read_only", "account_relationship": relationship}))
                self.assertEqual(intraday_slot_reservation(path, now)["reserved_slots"], 2)

    def test_missing_audit_preserves_reservation(self):
        from alpaca_paper import intraday_slot_reservation
        self.assertEqual(intraday_slot_reservation("/nonexistent/audit.json")["reserved_slots"], 2)

if __name__ == "__main__":
    unittest.main()
