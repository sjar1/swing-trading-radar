import copy
import unittest
from unittest.mock import patch
from test_bot2_expansion import T,M
import bot2_closed_repeat_review as r


class ClosedRepeat(unittest.TestCase):
    def test_section_classification(self):
        a={'a':{'status':'ok','value':1},'b':{'status':'unavailable'},'c':{'status':'ok','value':2},
           'd':{'status':'ok','data':{'status':'unavailable'}},'x':1}
        b=copy.deepcopy(a);b['c']['value']=3;b.pop('x')
        self.assertEqual(r._sections(a,b,['z']),{'a':'matched','b':'unchanged_with_unavailable',
            'c':'changed','d':'unchanged_with_unavailable','x':'missing_one','z':'missing_both'})
    def test_only_creation_time_normalized(self):
        a={'feeds':{'sip':{'quality':{'sip_prior_commitments':{'universe':{'status':'ok','data':
            {'created':'first','digest':'a','opens':['day']}}},'prior_sip_verification':{'status':'mismatch'}}}}}
        b=copy.deepcopy(a);b['feeds']['sip']['quality']['sip_prior_commitments']['universe']['data']['created']='second'
        self.assertEqual(r.normalized_quality(a,'sip'),r.normalized_quality(b,'sip'))
        b['feeds']['sip']['quality']['sip_prior_commitments']['universe']['data']['digest']='b'
        self.assertNotEqual(r.normalized_quality(a,'sip'),r.normalized_quality(b,'sip'))
        self.assertEqual(a['feeds']['sip']['quality']['sip_prior_commitments']['universe']['data']['created'],'first')
    def test_distinct_closed_provenance_and_missing(self):
        f={'window':{'open':T.isoformat(),'close':(T+210*M).isoformat(),'date':T.date().isoformat()}}
        a=dict(status='closed',orders_submitted=0,through=(T+209*M).isoformat(),
               captured_at=(T+231*M).isoformat(),feeds={})
        b=copy.deepcopy(a);b['captured_at']=(T+240*M).isoformat()
        with patch.object(r,'capture_audit') as audit:
            out=r.compare(f,a,b,T+232*M,T+241*M)
            self.assertEqual(out['independent_session_count'],1)
            self.assertEqual(out['status'],'changed_or_missing')
            self.assertEqual(out['counts']['unavailable'],2)
            self.assertEqual(audit.call_count,2)
            for bad,pub in [(a,T+241*M),(dict(b,status='partial'),T+241*M),
                            (dict(b,orders_submitted=1),T+241*M),
                            (dict(b,through=(T+208*M).isoformat()),T+241*M),(b,T+239*M)]:
                with self.assertRaises(ValueError):r.compare(f,a,bad,T+232*M,pub)
