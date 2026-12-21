import unittest
import bot2_lead_review as study
from test_bot2_expansion import T,x


class Review(unittest.TestCase):
    def test_paired(self):
        variants = x.combinations([],{},T,T)
        book = dict(closed=[dict(symbol='ABC',net=2,qty=10)],counts={})
        r = dict(mode='PAPER_DRY_RUN',orders_submitted=0,status='closed',feed='iex',
                 session='2026-12-21',variants=variants,
                 lead_trial=dict(confirmed=book,other=variants['spread'],missing=1))
        out = study.review([r,r])
        self.assertEqual(out['missing'],1)
        self.assertEqual(out['incremental']['stress'],180)
        self.assertEqual(out['incremental']['without_symbol'],0)
        self.assertEqual(out['incremental']['without_day'],0)
