import unittest
from datetime import datetime,timedelta,timezone
from bot2_coherent_input_shadow import review,SOURCE,_row,_quote,_quote_index
from bot2_crossfeed_asof import M
O=datetime(2026,12,29,14,30,tzinfo=timezone.utc);C=O+390*M;D=O+25*M;A=D+timedelta(seconds=10)
N=tuple('X'+chr(65+i//26)+chr(65+i%26) for i in range(500));Q=N[:26]
def bar(i,s='XAA',src='iex',mode='open',price=10,received=None,volume=5,unit='shares_per_minute'):
    end=O+(i+1)*M
    return dict(source=src,symbol=s,label=end if mode=='close' else end-M,revision_at=end,
        received_at=received or end,o=price,h=price,l=price,c=price,v=volume,volume_unit=unit)
def quote(s='XAA',t=D-timedelta(seconds=1),r=D-timedelta(milliseconds=500),**kw):
    return dict(source='iex',symbol=s,t=t,received_at=r,bp=9.99,ap=10.01,bs=5,**{'as':5},**kw)
def case(rows,quotes,mode='close',delay='2'):
    return review(rows,quotes,N,Q,O,C,A,[D])['entries'][0]['delays'][delay]['modes'][mode]['groups']['cohort']
class CoherentInput(unittest.TestCase):
    def test_alternate_entire_history_not_union(self):
        a=[bar(i) for i in range(12)]; b=[bar(i,src=SOURCE,mode='close') for i in range(12,25)]
        r=case(a+b,[quote()]);self.assertEqual(r['apparent_mixed_union_only'],1);self.assertEqual(r['challenger_joint'],0)
        b=[bar(i,src=SOURCE,mode='close') for i in range(25)]
        r=case(a+b,[quote()]);self.assertEqual((r['added'],r['original_joint'],r['challenger_joint']),(1,0,1))
    def test_conflict_veto_and_control_unchanged(self):
        a=[bar(i) for i in range(25)];b=[bar(i,src=SOURCE,mode='close',price=11) for i in range(25)]
        r=case(a+b,[quote()]);self.assertEqual((r['original_joint'],r['lost'],r['challenger_joint']),(1,1,0))
    def test_invalid_revision_veto(self):
        a=[bar(i) for i in range(25)]; b=[bar(3,src=SOURCE,mode='close',price=0)]
        self.assertEqual(case(a+b,[quote()])['partition']['invalid_revision'],1)
    def test_late_minute_and_future_quote(self):
        a=[bar(i) for i in range(24)]+[bar(24,received=D+timedelta(seconds=3))]
        self.assertEqual(case(a,[quote()])['original_joint'],0)
        self.assertEqual(case(a,[quote(t=D+timedelta(seconds=4),r=D+timedelta(seconds=4,milliseconds=1))],delay='5')['original_joint'],1)
        self.assertEqual(case([bar(i) for i in range(25)],[quote(r=D+timedelta(seconds=3))])['original_joint'],0)
    def test_at_cutoff_and_stale(self):
        a=[bar(i) for i in range(25)]
        self.assertEqual(case(a,[quote(r=D+timedelta(seconds=2))])['original_joint'],0)
        self.assertEqual(case(a,[quote(t=D-timedelta(seconds=4))])['original_joint'],0)
    def test_unverified_volume(self):
        a=[bar(i,unit='cumulative' if i==0 else 'shares_per_minute') for i in range(25)]
        self.assertEqual(case(a,[quote()])['complete_iex'],0)
    def test_conflicting_quote_no_resurrection(self):
        q=quote();bad=dict(q,bp=0)
        a=[bar(i) for i in range(25)]
        self.assertEqual(case(a,[q,bad])['fresh_quotes'],0)
    def test_later_conflict_not_known_at_earlier_cutoff(self):
        a=[bar(i) for i in range(25)]
        b=[bar(24,src=SOURCE,mode='close',price=11,received=D+timedelta(seconds=3))]
        self.assertEqual(case(a+b,[quote()])['challenger_joint'],1)
        # Refresh the independent quote before the later decision.
        q=quote(t=D+timedelta(seconds=4),r=D+timedelta(seconds=4,milliseconds=1))
        self.assertEqual(case(a+b,[quote(),q],delay='5')['lost'],1)
    def test_hypotheses_are_not_chosen_by_coverage(self):
        b=[bar(i,src=SOURCE,mode='close') for i in range(25)]
        self.assertEqual(case(b,[quote()],mode='close')['added'],1)
        self.assertEqual(case(b,[quote()],mode='open')['added'],0)
    def test_no_sip_or_incomplete_roster(self):
        with self.assertRaises(ValueError):review([bar(0,src='sip')],[],N,Q,O,C,A,[D])
        with self.assertRaises(ValueError):review([],[],N[:-1],Q,O,C,A,[D])
if __name__=='__main__':unittest.main()
