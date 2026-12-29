import unittest
from itertools import product
from bot2_entry_friction_budget import analyze,compare_entries
from bot2_expanded_close import COSTS

BASE=dict(entry=1000,stop=990,target=1030,qty=20,base_round_trip_cents=2,
          minimum_profit_cents=100,maximum_risk_cents=500,maximum_notional_cents=25000,
          maximum_entry_cents=1020,minimum_reward_risk_numerator=5,minimum_reward_risk_denominator=4)

class EntryFrictionBudgetTests(unittest.TestCase):
    def test_exact_algebra_matches_exhaustive_cent_grid(self):
        for risk,notional,profit,ratio,cost in product((15,40),(20,100),(0,5),((1,1),(5,4),(2,1)),(0,1)):
            inputs=dict(entry=5,stop=2,target=10,qty=3,base_round_trip_cents=cost,
                        minimum_profit_cents=profit,maximum_risk_cents=risk,maximum_notional_cents=notional,
                        maximum_entry_cents=8,minimum_reward_risk_numerator=ratio[0],minimum_reward_risk_denominator=ratio[1])
            rows=analyze(**inputs)['scenarios']
            for x in COSTS:
                k=cost+x
                valid=[e for e in range(3,10) if e<=8 and 3*e<=notional and 3*(e-2+k)<=risk
                       and 3*(10-e-k)>=profit and ratio[1]*(10-e-k)>=ratio[0]*(e-2+k)]
                self.assertEqual(rows[str(x)]['max_entry_cents'],max(valid,default=None))
                self.assertEqual(rows[str(x)]['within_economic_constraints'],5 in valid)

    def test_stress_never_increases_entry_capacity(self):
        r=analyze(**BASE)['scenarios']
        self.assertEqual(r['2']['max_entry_cents'],1003)
        self.assertEqual(r['2']['observed_entry_headroom_cents'],3)
        self.assertTrue(r['2']['within_economic_constraints'])
        self.assertAlmostEqual(r['2']['binary_target_stop_break_even_hit_rate'],14/40)
        self.assertEqual(r['5']['max_entry_cents'],1000)
        self.assertEqual(r['2']['hypothetical_net_if_target_cents'],520)
        self.assertEqual(r['2']['hypothetical_loss_if_stop_cents'],280)

    def test_deferred_entry_preserves_all_constraints(self):
        r=compare_entries(BASE,{**BASE,'entry':1005})
        self.assertTrue(r['worsened_primary_viability'])
        self.assertEqual(r['additional_entry_headroom_primary'],-5)
        self.assertEqual(r['potential_stressed_target_net_change_cents'],-100)
        with self.assertRaises(ValueError):compare_entries(BASE,{**BASE,'entry':1005,'qty':10})

    def test_infeasible_no_implied_probability(self):
        r=analyze(**{**BASE,'entry':1029,'maximum_risk_cents':1})['scenarios']['5']
        self.assertFalse(r['reachable'])
        self.assertIsNone(r['max_entry_cents'])
        self.assertIsNone(r['binary_target_stop_break_even_hit_rate'])
        self.assertFalse(analyze(**BASE)['execution_admitted'])

    def test_reject_invalid_economic_inputs(self):
        for d in ({'entry':990},{'qty':True},{'base_round_trip_cents':-1},
                  {'minimum_reward_risk_denominator':0},{'target':999}):
            with self.assertRaises(ValueError):analyze(**{**BASE,**d})

if __name__=='__main__':unittest.main()
