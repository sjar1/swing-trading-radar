import unittest
from datetime import datetime
from bot2_data_schedule_gate import decide

def t(v):return datetime.fromisoformat(v)

class Gate(unittest.TestCase):
    def test_dec22_late_close_accepted(self):
        r=decide('35 21 * * 1-5',t('2026-12-22T22:13:32+00:00'),t('2026-12-22T22:13:40+00:00'))
        self.assertTrue(r['ready']);self.assertEqual(r['slot'],'close');self.assertEqual(r['delay_minutes'],38)
    def test_late_midday_winter(self):
        r=decide('27 18 * * 1-5',t('2026-12-22T20:28:25+00:00'),t('2026-12-22T20:28:33+00:00'))
        self.assertTrue(r['ready']);self.assertEqual(r['delay_minutes'],121)
    def test_dst_counterpart_rejected_even_when_delayed(self):
        self.assertFalse(decide('35 20 * * 1-5',t('2026-12-22T22:13:32+00:00'),t('2026-12-22T22:13:40+00:00'))['ready'])
    def test_summer(self):
        self.assertTrue(decide('35 20 * * 1-5',t('2026-07-21T20:36:00+00:00'),t('2026-07-21T20:37:00+00:00'))['ready'])
        self.assertFalse(decide('35 21 * * 1-5',t('2026-07-21T21:36:00+00:00'),t('2026-07-21T21:37:00+00:00'))['ready'])
    def test_next_day_rejected(self):
        self.assertFalse(decide('27 15 * * 1-5',t('2026-12-21T16:00:00+00:00'),t('2026-12-22T15:30:00+00:00'))['ready'])
    def test_pre_due_and_night_rejected(self):
        self.assertFalse(decide('27 15 * * 1-5',t('2026-12-22T15:26:00+00:00'),t('2026-12-22T15:28:00+00:00'))['ready'])
        self.assertFalse(decide('35 21 * * 1-5',t('2026-12-22T22:00:00+00:00'),t('2026-12-23T01:00:00+00:00'))['ready'])
    def test_weekend(self):
        self.assertFalse(decide('27 15 * * 1-5',t('2026-12-26T15:30:00+00:00'),t('2026-12-26T15:31:00+00:00'))['ready'])
