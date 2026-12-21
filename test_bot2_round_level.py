import unittest
from bot2_round_level import clear_path, compare


class RoundLevel(unittest.TestCase):
    def test_boundary(self):
        for entry,target,expected in [(9.99,10,True),(9.99,10.01,False),(10,10.01,True),(10.01,11.01,False)]:
            self.assertEqual(clear_path(dict(entry=entry,target=target)),expected)

    def test_empty(self):
        self.assertEqual(compare({})['incremental']['stress'],0)
