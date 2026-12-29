import itertools
import unittest
from unittest.mock import patch
from bot2_stream_capacity_frontier import membership_bounds,stratified_bounds,target_passes,allocation,evaluate

def subsets(n,k):
    return [set(v) for v in itertools.combinations(range(n),k)]

class CapacityTests(unittest.TestCase):
    def test_exact_frechet_exhaustive_fixed_selected_subset(self):
        for n in range(7):
            for k in range(n+1):
                for a in range(k+1):
                    alt=subsets(k,a)
                    for b in range(n+1):
                        values=[len(x|y) for x in subsets(n,b) for y in alt]
                        self.assertEqual(membership_bounds(n,b,k,a),(min(values),max(values)))

    def test_stratified_bounds_exhaustive_small_populations(self):
        n,c=5,2
        for k in range(n+1):
            for cs in range(max(0,k-(n-c)),min(k,c)+1):
                selection=set(range(cs))|set(range(c,c+k-cs))
                for bc in range(c+1):
                    for br in range(n-c+1):
                        for rate in (0,50,99,100):
                            a=cs*rate//100;b=(k-cs)*rate//100
                            base=[x|{c+i for i in y} for x in subsets(c,bc) for y in subsets(n-c,br)]
                            alternate=[set(x)|set(y) for x in itertools.combinations(sorted(selection&set(range(c))),a)
                                       for y in itertools.combinations(sorted(selection-set(range(c))),b)]
                            values=[len(x|y) for x in base for y in alternate]
                            v=stratified_bounds(n,c,bc+br,bc,k,cs,rate)
                            self.assertEqual((v['union_lower'],v['union_upper']),(min(values),max(values)))
                            self.assertEqual(v['added_upper'],max(values)-bc-br)

    def test_retained_deep_cohort_overlap_tightens_generic_bound(self):
        x=stratified_bounds(500,26,161,20,250,26,100)
        self.assertEqual((x['union_lower'],x['union_upper']),(250,391))
        self.assertEqual((x['added_lower'],x['added_upper']),(89,230))
        self.assertEqual(x['alternate_directions_assumed'],250)
        self.assertEqual(stratified_bounds(500,26,161,20,250,26,99)['alternate_directions_assumed'],246)

    def test_target_exclusion_exact_marginal(self):
        self.assertEqual([target_passes(i,500,375) for i in (374,375,376)],[0,125,500])
        self.assertEqual(target_passes(500,500,375),500)
        with self.assertRaises(ValueError):target_passes(501,500,375)

    def test_quota_and_headroom_never_change_book_allocation(self):
        for k,units in [(26,60),(100,134),(150,184),(250,284)]:
            r=allocation(k)
            self.assertEqual(r['units'],units);self.assertTrue(r['feasible'])
            self.assertEqual(r['stock_book_streams'],26)
            self.assertGreaterEqual(r['remaining'],16)
        self.assertFalse(allocation(251)['feasible'])
        self.assertFalse(allocation(250,299)['feasible'])
        self.assertFalse(allocation(26,75)['feasible'])
        for x in (0,True,501):
            with self.assertRaises(ValueError):allocation(x)
        with self.assertRaises(ValueError):allocation(26,301)

    def test_invalid_margins_are_rejected(self):
        for args in [(5,1,2,3),(5,6,2,1),(5,True,2,1),(-1,0,0,0)]:
            with self.assertRaises(ValueError):membership_bounds(*args)
        for args in [(500,26,1,2,250,26,100),(500,26,10,1,250,27,100),
                     (500,26,500,0,250,26,100),(500,26,10,1,250,26,101)]:
            with self.assertRaises(ValueError):stratified_bounds(*args)

    @patch('bot2_stream_capacity_frontier.review',return_value={'status':'unavailable'})
    def test_missing_receipt_not_zero_coverage(self,_):
        self.assertEqual(evaluate({}, {}, '', '', [])['status'],'unavailable')

    @patch('bot2_stream_capacity_frontier.freeze')
    @patch('bot2_stream_capacity_frontier.review',return_value={'status':'measured','capture_status':'closed'})
    def test_synthetic_receipt_pipeline_excludes_self_and_reports_sensitivity(self,review,freeze):
        n=tuple(str(i) for i in range(500));co=n[:26]
        freeze.return_value=dict(ranked=n,eligible=n[:465],original_cohort=co,ranked_sha256='fixture')
        def group(counts):
            return {'alternatives':{'original_minute':{'boundary_rows':[dict(time=str(i),distinct_observed=k) for i,k in enumerate(counts)]}}}
        report={'session':'fixture','quality_cohort':{'symbols':list(co)},'peer_range_recovery':{'data':{'groups':{'universe':group([150,127,126]),'quality_cohort':group([20,20,0])}}}}
        r=evaluate(report,{},'closepub','frozenpub',[])
        self.assertEqual(r['required_distinct_for_all_targets'],376)
        self.assertEqual(r['original_minute_directions'],403)
        self.assertEqual(r['tiers']['26']['scenarios']['100']['full_gate_possible_boundaries'],0)
        x=r['tiers']['250']['scenarios']['100']
        self.assertEqual(x['full_gate_possible_boundaries'],2)
        self.assertEqual(x['impossible_even_best_overlap'],1)
        self.assertEqual(x['target_gate_pass_upper'],1000)
        self.assertEqual(x['full_gate_guaranteed_under_assumption_boundaries'],0)
        self.assertEqual(r['network_calls'],0);self.assertFalse(r['admitted_for_execution'])
        freeze.assert_called_once_with({},published='frozenpub',expected_prior=[])
        report['quality_cohort']['symbols']=['x']
        with self.assertRaises(ValueError):evaluate(report,{},'closepub','frozenpub',[])

if __name__=='__main__':unittest.main()
