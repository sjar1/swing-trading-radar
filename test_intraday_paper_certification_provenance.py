import unittest
from datetime import datetime,timedelta,timezone
from intraday_paper_certification_provenance import review,REQUIRED,ProvenanceBlocked
NOW=datetime(2026,11,30,tzinfo=timezone.utc)
def records():
    return {k:dict(passed=False,source="github_actions",reference="run:123",
                   observed_at=NOW,scope="offline simulation") for k in REQUIRED}
class ProvenanceTests(unittest.TestCase):
    def run_review(self,r=None,**kw):
        return review(records=records() if r is None else r,now=kw.get("now",NOW))
    def test_default_blocked(self):self.assertFalse(self.run_review()["certified_for_single_order"])
    def test_all_true_still_blocked(self):
        r=records()
        for v in r.values():v["passed"]=True
        self.assertFalse(self.run_review(r)["execution_enabled"])
    def test_no_auto(self):self.assertFalse(self.run_review()["automatic_trading_enabled"])
    def test_no_writes(self):
        r=self.run_review()
        self.assertEqual((r["broker_writes"],r["database_writes"]),(0,0))
    def test_external_not_authenticated(self):self.assertFalse(self.run_review()["source_authenticity_verified"])
    def test_missing_key(self):
        r=records();r.pop(next(iter(r)))
        with self.assertRaises(ProvenanceBlocked):self.run_review(r)
    def test_extra_key(self):
        r=records();r["bypass"]={}
        with self.assertRaises(ProvenanceBlocked):self.run_review(r)
    def test_wrong_shape(self):
        r=records();r[next(iter(r))]["extra"]=1
        with self.assertRaises(ProvenanceBlocked):self.run_review(r)
    def test_integer_pass(self):
        r=records();r[next(iter(r))]["passed"]=1
        with self.assertRaises(ProvenanceBlocked):self.run_review(r)
    def test_missing_reference(self):
        r=records();r[next(iter(r))]["reference"]=""
        with self.assertRaises(ProvenanceBlocked):self.run_review(r)
    def test_missing_scope(self):
        r=records();r[next(iter(r))]["scope"]=""
        with self.assertRaises(ProvenanceBlocked):self.run_review(r)
    def test_unknown_source(self):
        r=records();r[next(iter(r))]["source"]="self_report"
        with self.assertRaises(ProvenanceBlocked):self.run_review(r)
    def test_naive_time(self):
        r=records();r[next(iter(r))]["observed_at"]=datetime(2026,11,30)
        with self.assertRaises(ProvenanceBlocked):self.run_review(r)
    def test_future_time(self):
        r=records();r[next(iter(r))]["observed_at"]=NOW+timedelta(seconds=1)
        with self.assertRaises(ProvenanceBlocked):self.run_review(r)
    def test_naive_clock(self):
        with self.assertRaises(ProvenanceBlocked):self.run_review(now=datetime(2026,11,30))
    def test_operator_cannot_certify_exclusivity(self):
        r=records();k="component:account_exclusive_use_verified"
        r[k]["passed"]=True;r[k]["source"]="operator_attestation"
        self.assertIn(k+":unverified_or_insufficient_source",self.run_review(r)["provenance_issues"])
    def test_disposable_cannot_certify_production(self):
        r=records();k="component:production_durable_attempt_adapter_verified"
        r[k]["passed"]=True;r[k]["source"]="disposable_postgres"
        self.assertIn(k+":unverified_or_insufficient_source",self.run_review(r)["provenance_issues"])
    def test_disposable_scenario_count(self):
        r=records();k="scenario:cancel_timeout_no_retry"
        r[k]["passed"]=True;r[k]["source"]="disposable_postgres"
        self.assertEqual(self.run_review(r)["scenario_checks_passed"],1)
    def test_component_true_does_not_override(self):
        r=records();k="component:account_identity_verified"
        r[k]["passed"]=True;r[k]["source"]="paper_broker_read_only"
        self.assertFalse(self.run_review(r)["production_execution_gate_open"])
    def test_all_sources_no_authorization(self):
        r=records()
        for v in r.values():v["passed"]=True;v["source"]="paper_broker_read_only"
        self.assertFalse(self.run_review(r)["certified_for_single_order"])
if __name__=="__main__":unittest.main()
