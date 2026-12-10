from datetime import datetime
from decimal import Decimal
import unittest
from unittest.mock import patch

import swing_open_exit_preview as preview


class OpeningExitTests(unittest.TestCase):
    def test_execution_gate_rejects_dispatch_and_retry(self):
        env = {"BOT1_OPENING_EXIT_REPLACEMENTS": "true", "GITHUB_EVENT_NAME": "schedule",
               "GITHUB_REF": "refs/heads/main", "GITHUB_RUN_ATTEMPT": "1"}
        self.assertTrue(preview.execution_enabled(env))
        for key, value in (("GITHUB_EVENT_NAME", "workflow_dispatch"),
                           ("GITHUB_RUN_ATTEMPT", "2"), ("GITHUB_REF", "refs/heads/test"),
                           ("BOT1_OPENING_EXIT_REPLACEMENTS", "")):
            self.assertFalse(preview.execution_enabled({**env, key: value}))

    def test_one_leg_patch_and_post_replacement_coverage(self):
        now = datetime(2026, 12, 10, 8, 45, tzinfo=preview.CENTRAL)
        for rule, field in (("raise_stop", "stop_price"), ("bring_target_closer", "limit_price")):
            with self.subTest(rule=rule):
                common = {"symbol": "TEST", "side": "sell", "qty": "1", "filled_qty": "0",
                          "status": "new", "time_in_force": "gtc"}
                target = dict(common, id="target", type="limit", limit_price="13")
                stop = dict(common, id="stop", type="stop", stop_price="9", status="held")
                selected, sibling = (stop, target) if rule == "raise_stop" else (target, stop)
                plan = {"rule": rule, "proposed": "11", "holding_day": 4}
                changed = dict(selected, id="replacement", **{field: "11"})
                client_id = "bot1-open-exit-20261210-TEST"
                with (patch.object(preview, "datetime", wraps=datetime) as clock,
                      patch.object(preview, "evaluate", return_value={**plan, "_pair": (target, stop)}),
                      patch.object(preview, "linked_pair", return_value=(changed, sibling)),
                      patch.object(preview, "request", return_value={"client_order_id": client_id}) as write,
                      patch.object(preview, "broker", side_effect=[
                          RuntimeError("Alpaca paper API GET /v2/orders:by_client_order_id returned HTTP 404"),
                          {"qty": "1"}, [], target, stop, {"is_open": True, "timestamp": now.isoformat()},
                          changed, {"qty": "1"}, [], [],
                      ])):
                    clock.now.return_value = now
                    result = preview.replace_one("TEST", plan, "1", {}, [], now.date())
                self.assertEqual(result["status"], "replacement_and_coverage_verified")
                write.assert_called_once_with("PATCH", "/v2/orders/" + selected["id"],
                                              {field: "11", "client_order_id": client_id})

    def test_duplicate_and_changed_position_skip_writes(self):
        now = datetime(2026, 12, 10, 8, 45, tzinfo=preview.CENTRAL)
        with patch.object(preview, "broker", return_value={}), patch.object(preview, "request") as write:
            self.assertEqual(preview.replace_one("TEST", {}, "1", {}, [], now.date())["skip"],
                             "daily_replacement_already_exists")
            write.assert_not_called()
        with (patch.object(preview, "datetime", wraps=datetime) as clock,
              patch.object(preview, "broker", side_effect=[
                  RuntimeError("Alpaca paper API GET /v2/orders:by_client_order_id returned HTTP 404"),
                  {"qty": "2"},
              ]), patch.object(preview, "request") as write):
            clock.now.return_value = now
            self.assertEqual(preview.replace_one("TEST", {}, "1", {}, [], now.date())["skip"],
                             "position_quantity_changed")
            write.assert_not_called()

    def test_conflicting_same_id_is_not_accepted(self):
        common = {"symbol": "TEST", "side": "sell", "qty": "1", "filled_qty": "0",
                  "status": "new", "time_in_force": "gtc"}
        stop = dict(common, id="stop", type="stop", stop_price="9", status="held")
        target = dict(common, id="target", type="limit", limit_price="13", order_class="oco", legs=[stop])
        self.assertTrue(preview.linked_pair([target], [], "TEST", Decimal(1)))
        self.assertIsNone(preview.linked_pair([target], [dict(stop, stop_price="8")], "TEST", Decimal(1)))
