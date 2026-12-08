"""Offline transport tests: no broker network access or credentials."""
import io
import json
import unittest
from urllib.parse import urlparse
from short_hold_paper_history_collector import collect, fetch_json, advisory_stop_visibility, PAPER_HOST


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self
    def __exit__(self, *args):
        self.close()


class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        def transport(req, timeout):
            self.calls.append((req.full_url, req.get_method()))
            assert req.full_url.startswith(PAPER_HOST + "/v2/")
            if urlparse(req.full_url).path == "/v2/positions":
                payload = [{"symbol": "TEST", "qty": "10"}]
            else:
                payload = [{"id": "entry", "symbol": "TEST", "status": "filled",
                            "submitted_at": "2026-12-01T20:00:00Z"}]
            return FakeResponse(json.dumps(payload).encode())
        self.transport = transport

    def test_get_only_and_no_automatic_execution(self):
        snapshot = collect(key="fake-paper-key", secret="fake-paper-secret",
                           transport=self.transport)
        self.assertEqual(len(self.calls), 2)
        self.assertTrue(all(method == "GET" for _, method in self.calls))
        self.assertFalse(snapshot["history_complete"])
        self.assertEqual(snapshot["entry_metadata"], {})
        self.assertFalse(snapshot["automatic_time_based_selling_enabled"])
        self.assertEqual(snapshot["orders_submitted"], 0)

    def test_credentials_required(self):
        with self.assertRaises(ValueError):
            collect(key="", secret="")

    def test_invalid_path_rejected(self):
        with self.assertRaises(ValueError):
            fetch_json("https://api.alpaca.markets/v2/orders",
                       key="key", secret="secret", transport=self.transport)

    def test_malformed_order_fails_closed(self):
        def transport(req, timeout):
            payload = [] if "/positions" in req.full_url else [{"symbol": "TEST"}]
            return FakeResponse(json.dumps(payload).encode())
        with self.assertRaises(ValueError):
            collect(key="key", secret="secret", transport=transport)

    def test_bad_positions_fails_closed(self):
        def transport(req, timeout):
            return FakeResponse(json.dumps({"error": "bad"}).encode())
        with self.assertRaises(ValueError):
            collect(key="key", secret="secret", transport=transport)


    def test_repeated_order_ids_fail_closed(self):
        def transport(req, timeout):
            payload = [] if "/positions" in req.full_url else [
                {"id": "same", "submitted_at": "2026-12-01T20:00:00Z"},
                {"id": "same", "submitted_at": "2026-12-01T19:00:00Z"}]
            return FakeResponse(json.dumps(payload).encode())
        with self.assertRaisesRegex(ValueError, "Duplicate broker order"):
            collect(key="key", secret="secret", transport=transport)

    def test_missing_order_timestamp_fails_closed(self):
        def transport(req, timeout):
            payload = [] if "/positions" in req.full_url else [{"id": "entry"}]
            return FakeResponse(json.dumps(payload).encode())
        with self.assertRaisesRegex(ValueError, "timestamp missing"):
            collect(key="key", secret="secret", transport=transport)

    def test_ambiguous_full_page_boundary_fails_closed(self):
        def transport(req, timeout):
            payload = [] if "/positions" in req.full_url else [
                {"id": str(i), "submitted_at": "2026-12-01T20:00:00Z"}
                for i in range(500)]
            return FakeResponse(json.dumps(payload).encode())
        with self.assertRaisesRegex(ValueError, "Ambiguous timestamp boundary"):
            collect(key="key", secret="secret", transport=transport)

    def test_overlapping_next_page_fails_closed(self):
        def transport(req, timeout):
            if "/positions" in req.full_url:
                payload = []
            elif "until=" in req.full_url:
                payload = [{"id": "older", "submitted_at": "2026-12-01T20:00:00Z"}]
            else:
                payload = [{"id": str(i), "submitted_at":
                           "2026-12-01T20:00:00Z" if i == 499 else
                           "2026-12-02T20:00:00Z"} for i in range(500)]
            return FakeResponse(json.dumps(payload).encode())
        with self.assertRaisesRegex(ValueError, "Overlapping"):
            collect(key="key", secret="secret", transport=transport)

    def test_unapproved_paper_get_routes_rejected(self):
        for path in ("/v2/account", "/v2/orders", "/v2/orders/123",
                     "/v2/positions?symbol=TEST", "/v2/orders?status=open",
                     "/v2/orders?status=all&limit=500&nested=true&direction=asc",
                     "/v2/orders?status=all&limit=500&nested=true&direction=desc&foo=1"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                fetch_json(path, key="key", secret="secret", transport=self.transport)

    def test_approved_history_get_route(self):
        result = fetch_json("/v2/orders?status=all&limit=500&nested=true&direction=desc",
                            key="key", secret="secret", transport=self.transport)
        self.assertEqual(result[0]["id"], "entry")
        self.assertEqual(self.calls[-1][1], "GET")

    def test_malformed_and_duplicate_positions_fail_closed(self):
        bad_positions = ([None], [{"qty": "2"}],
                         [{"symbol": ""}], [{"symbol": "TEST"}, {"symbol": "TEST"}],
                         [{"symbol": "TEST", "qty": "NaN"}],
                         [{"symbol": "TEST", "qty": "-2"}],
                         [{"symbol": "TEST", "qty": "0"}],
                         [{"symbol": "TEST", "qty": "bad"}])
        for positions in bad_positions:
            def transport(req, timeout):
                payload = positions if "/positions" in req.full_url else []
                return FakeResponse(json.dumps(payload).encode())
            with self.subTest(positions=positions), self.assertRaises(ValueError):
                collect(key="key", secret="secret", transport=transport)

    def test_bad_or_unsorted_order_timestamps_fail_closed(self):
        cases = (
            [{"id": "a", "submitted_at": "not-a-time"}],
            [{"id": "a", "submitted_at": "2026-12-01T20:00:00"}],
            [{"id": "a", "submitted_at": "2026-12-01T19:00:00Z"},
             {"id": "b", "submitted_at": "2026-12-01T20:00:00Z"}],
        )
        for orders in cases:
            def transport(req, timeout):
                payload = [] if "/positions" in req.full_url else orders
                return FakeResponse(json.dumps(payload).encode())
            with self.subTest(orders=orders), self.assertRaises(ValueError):
                collect(key="key", secret="secret", transport=transport)

    def test_same_instant_different_timezone_boundary_fails_closed(self):
        def transport(req, timeout):
            if "/positions" in req.full_url:
                payload = []
            elif "until=" in req.full_url:
                payload = [{"id": "overlap", "submitted_at": "2026-12-01T15:00:00-05:00"}]
            else:
                payload = [{"id": str(i), "submitted_at":
                            "2026-12-01T20:00:00Z" if i == 499 else
                            "2026-12-02T20:00:00Z"} for i in range(500)]
            return FakeResponse(json.dumps(payload).encode())
        with self.assertRaisesRegex(ValueError, "Overlapping"):
            collect(key="key", secret="secret", transport=transport)

    def test_same_instant_mixed_timezone_full_page_fails_closed(self):
        def transport(req, timeout):
            payload = [] if "/positions" in req.full_url else [
                {"id": str(i), "submitted_at":
                 "2026-12-01T15:00:00-05:00" if i == 498 else
                 "2026-12-01T20:00:00Z" if i == 499 else
                 "2026-12-02T20:00:00Z"} for i in range(500)]
            return FakeResponse(json.dumps(payload).encode())
        with self.assertRaisesRegex(ValueError, "Ambiguous timestamp boundary"):
            collect(key="key", secret="secret", transport=transport)

    def test_invalid_credentials_rejected_before_network(self):
        for key, secret in ((None, "secret"), (123, "secret"), ("key", None),
                            (" ", "secret"), ("key", " "),
                            ("key" + chr(10) + "unsafe", "secret"), ("key", "secret" + chr(13) + "unsafe")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                collect(key=key, secret=secret, transport=self.transport)


    def test_advisory_stop_visibility_counts_only(self):
        positions = [{"symbol": "A", "qty": "10"}, {"symbol": "B", "qty": "3"},
                     {"symbol": "C", "qty": "2"}]
        orders = [
            {"id": "stop-a", "symbol": "A", "side": "sell", "type": "stop",
             "status": "accepted", "qty": "10", "filled_qty": "0", "stop_price": "9.50", "time_in_force": "gtc"},
            {"id": "stop-c", "symbol": "C", "side": "sell", "type": "stop",
             "status": "accepted", "qty": "1", "filled_qty": "0", "stop_price": "9.50"},
        ]
        result = advisory_stop_visibility(positions, orders)
        self.assertEqual(result["positions_with_visible_stop"], 1)
        self.assertEqual(result["positions_with_visible_gtc_stop"], 1)
        self.assertEqual(result["positions_with_non_gtc_or_unknown_stop"], 0)
        self.assertEqual(result["positions_without_visible_stop"], 1)
        self.assertEqual(result["positions_with_ambiguous_stops"], 1)
        self.assertEqual(result["status"], "ADVISORY_VISIBILITY_ONLY")
        self.assertNotIn("symbol", result)

    def test_conflicting_nested_stop_records_fail_closed(self):
        positions = [{"symbol": "A", "qty": "10"}]
        orders = [{"id": "same", "symbol": "A", "side": "sell",
                   "type": "stop", "status": "accepted", "qty": "10"},
                  {"id": "same", "symbol": "A", "side": "sell",
                   "type": "stop", "status": "canceled", "qty": "10"}]
        result = advisory_stop_visibility(positions, orders)
        self.assertEqual(result["status"], "UNVERIFIED_CONFLICTING_ORDER_RECORDS")
        self.assertEqual(result["positions_with_visible_stop"], 0)
        self.assertEqual(result["positions_with_ambiguous_stops"], 1)
        self.assertEqual(result["positions_without_visible_stop"], 0)


    def test_missing_stop_price_or_fill_quantity_is_ambiguous(self):
        positions = [{"symbol": "A", "qty": "10"}]
        for extra in ({"filled_qty": "0"}, {"stop_price": "9.5"},
                      {"filled_qty": "0", "stop_price": "0"},
                      {"filled_qty": "-1", "stop_price": "9.5"}):
            order = {"id": "stop", "symbol": "A", "side": "sell",
                     "type": "stop", "status": "accepted", "qty": "10", **extra}
            result = advisory_stop_visibility(positions, [order])
            with self.subTest(extra=extra):
                self.assertEqual(result["positions_with_visible_stop"], 0)
                self.assertEqual(result["positions_with_ambiguous_stops"], 1)


    def test_day_and_unknown_tif_are_not_counted_as_gtc(self):
        positions = [{"symbol": "A", "qty": "10"}]
        for tif in ("day", None, "ioc"):
            order = {"id": "stop", "symbol": "A", "side": "sell",
                     "type": "stop", "status": "accepted", "qty": "10",
                     "filled_qty": "0", "stop_price": "9.5"}
            if tif is not None:
                order["time_in_force"] = tif
            result = advisory_stop_visibility(positions, [order])
            with self.subTest(tif=tif):
                self.assertEqual(result["positions_with_visible_stop"], 1)
                self.assertEqual(result["positions_with_visible_gtc_stop"], 0)
                self.assertEqual(result["positions_with_non_gtc_or_unknown_stop"], 1)

    def test_multiple_active_stops_are_ambiguous(self):
        positions = [{"symbol": "A", "qty": "10"}]
        orders = [{"id": str(i), "symbol": "A", "side": "sell",
                   "type": "stop", "status": "accepted", "qty": "10",
                   "filled_qty": "0", "stop_price": "9.5",
                   "time_in_force": "gtc"} for i in range(2)]
        result = advisory_stop_visibility(positions, orders)
        self.assertEqual(result["positions_with_ambiguous_stops"], 1)
        self.assertEqual(result["positions_with_visible_gtc_stop"], 0)


    def test_competing_active_sells_are_ambiguous(self):
        positions = [{"symbol": "A", "qty": "10"}]
        stop = {"id": "stop", "symbol": "A", "side": "sell",
                "type": "stop", "status": "accepted", "qty": "10",
                "filled_qty": "0", "stop_price": "9", "time_in_force": "gtc"}
        target = {"id": "target", "symbol": "A", "side": "sell",
                  "type": "limit", "status": "accepted", "qty": "10"}
        extra = {"id": "extra", "symbol": "A", "side": "sell",
                 "type": "limit", "status": "accepted", "qty": "10"}
        for orders in ([stop, target, extra],
                       [stop, {"id": "market", "symbol": "A", "side": "sell",
                               "type": "market", "status": "accepted", "qty": "10"}]):
            with self.subTest(orders=orders):
                result = advisory_stop_visibility(positions, orders)
                self.assertEqual(result["positions_with_ambiguous_stops"], 1)
                self.assertEqual(result["positions_with_visible_gtc_stop"], 0)
        # An ordinary bracket-shaped stop and target remain advisory-visible.
        result = advisory_stop_visibility(positions, [stop, target])
        self.assertEqual(result["positions_with_visible_gtc_stop"], 1)
        self.assertEqual(result["status"], "ADVISORY_VISIBILITY_ONLY")

if __name__ == "__main__":
    unittest.main()
