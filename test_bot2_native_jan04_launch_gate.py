import unittest
from bot2_native_jan04_launch_gate import *

def run(i=1,event='schedule',branch='main',created=DAY+'T14:52:01Z'):
    return dict(id=i,actor={'login':'sjar1'},head_repository={'full_name':REPO},
                path=WORKFLOW,event=event,head_branch=branch,created_at=created,run_attempt=1)
def listing(rows):return dict(total_count=len(rows),workflow_runs=rows)
def marks(rows):return dict(total_count=len(rows),artifacts=rows)
class Gate(unittest.TestCase):
    def check(self,rows,i=1,now=DAY+'T15:05:00Z',m=None,attempt=1):
        return launch(listing(rows),i,attempt,now,marks(m or []))
    def test_primary_then_backup(self):
        p=run();b=run(2,created=DAY+'T15:02:00Z')
        self.assertEqual(self.check([b,p]),'eligible_once')
        self.assertEqual(self.check([p,b],2),'earlier_launch_exists')
    def test_backup_wins_if_primary_absent(self):
        b=run(2,created=DAY+'T15:02:00Z')
        self.assertEqual(self.check([b],2),'eligible_once')
    def test_manual_only_window_and_branch(self):
        m=run(2,'workflow_dispatch',BRANCH,DAY+'T15:05:00Z')
        self.assertEqual(self.check([m],2),'eligible_once')
        self.assertEqual(self.check([run(),m],2),'earlier_launch_exists')
        self.assertEqual(self.check([dict(m,head_branch='main')],2),'not_eligible')
    def test_date_and_rerun_fail(self):
        self.assertEqual(self.check([run()],now=DAY+'T15:16:00Z'),'outside_launch_window')
        self.assertEqual(self.check([run()],attempt=2),'wrong_attempt')
        self.assertEqual(self.check([dict(run(),run_attempt=2)]),'wrong_attempt')
    def test_marker_blocks(self):
        self.assertEqual(self.check([run()],m=[{'name':MARKER}]),'attempt_already_marked')
    def test_incomplete_history_fails(self):
        with self.assertRaises(ValueError):launch(dict(total_count=2,workflow_runs=[run()]),1,1,DAY+'T15:05:00Z',marks([]))
    def test_missing_snapshot_and_duplicate(self):
        with self.assertRaises(ValueError):choose_artifact(marks([]))
        a=self.artifact()
        self.assertEqual(choose_artifact(marks([a])),a)
        with self.assertRaises(ValueError):choose_artifact(marks([a,a]))
    def artifact(self):
        return dict(id=7,name=NAME,digest='sha256:'+'a'*64,size_in_bytes=123,expired=False,
                    created_at=DAY+'T12:01:00Z',workflow_run=dict(id=5,head_branch='main',head_sha='a'*40))
    def test_upstream_binding(self):
        a=self.artifact()
        r=dict(id=5,head_sha='a'*40,head_branch='main',path=UPSTREAM,workflow_id=UPSTREAM_ID,
            head_repository={'full_name':REPO},actor={'login':'sjar1'},run_attempt=1,status='completed',
            conclusion='success',created_at=DAY+'T11:30:00Z')
        self.assertTrue(upstream(a,r,{'sha':UPSTREAM_BLOB},{'sha':UPSTREAM_HISTORY_BLOB}))
        with self.assertRaises(ValueError):upstream(a,r,{'sha':'bad'},{'sha':UPSTREAM_HISTORY_BLOB})

if __name__=='__main__':unittest.main()
