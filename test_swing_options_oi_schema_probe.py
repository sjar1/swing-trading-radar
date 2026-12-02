import unittest
from swing_options_oi_schema_probe import categorize_oi, summarize_oi

class TestOISchemaProbe(unittest.TestCase):
    def test_integer_threshold(self):
        self.assertEqual(categorize_oi({"open_interest": 99}), "integer_below_100")
        self.assertEqual(categorize_oi({"open_interest": 100}), "integer_at_least_100")

    def test_numeric_string_classified_not_auto_accepted(self):
        self.assertEqual(categorize_oi({"open_interest": "200"}), "string_at_least_100")
        self.assertEqual(categorize_oi({"open_interest": "005"}), "string_below_100")

    def test_missing_null_bool_and_bad_strings(self):
        self.assertEqual(categorize_oi({}), "missing")
        self.assertEqual(categorize_oi({"open_interest": None}), "null")
        self.assertEqual(categorize_oi({"open_interest": True}), "boolean_invalid")
        for bad in ("", " 100", "-1", "NaN", "1.5", "1e4"):
            self.assertEqual(categorize_oi({"open_interest": bad}), "string_invalid")

    def test_summary_only_categories(self):
        r = summarize_oi([{"open_interest": "100"}, {"open_interest": 200},
                          {"open_interest": 4}, {}])
        self.assertEqual(r["sampled"], 4)
        self.assertEqual(r["current_validator_accepts"], 1)
        self.assertEqual(r["numeric_string_at_least_100_not_yet_accepted"], 1)
        self.assertNotIn("200", str(r))

    def test_bad_payload(self):
        with self.assertRaises(ValueError):
            summarize_oi({})

if __name__ == "__main__":
    unittest.main()
