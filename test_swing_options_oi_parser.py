import unittest
from swing_options_oi_parser import parse_open_interest

class TestOIParser(unittest.TestCase):
    def test_whole_numeric_strings(self):
        self.assertEqual(parse_open_interest("100"), 100)
        self.assertEqual(parse_open_interest("005"), 5)
        self.assertEqual(parse_open_interest("0"), 0)
    def test_native_int(self):
        self.assertEqual(parse_open_interest(123), 123)
    def test_invalid_rejected(self):
        for v in (None, True, False, -1, "-1", " 100", "", "NaN", "1.0", "1e3", 100.0, "１２３", "9" * 13):
            self.assertIsNone(parse_open_interest(v), repr(v))

if __name__ == "__main__":
    unittest.main()
