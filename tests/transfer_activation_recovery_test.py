"""Focused activation failure recovery; no Docker, credentials or network."""
import sys,unittest
from pathlib import Path
from types import SimpleNamespace
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[1]/'image')]
from account_transfer import Transfers
from creation_progress import CreationFailure

class RecoveryTests(unittest.TestCase):
 def fixture(self,fail=True,cleanup_fail=False):
  events=[];t=Transfers.__new__(Transfers)
  def wait(card):
   if fail:raise CreationFailure('container_readiness_failed')
  control=SimpleNamespace(load=lambda owner:{'container':'fake-A'},start=lambda owner:events.append('start'),wait_started=wait,inspect=lambda card:{'State':{'Running':False}})
  t.broker=SimpleNamespace(protection=SimpleNamespace(control=control,phase=lambda *a:events.append('ready')))
  t.save=lambda job,**values:job.update(values)
  def run(args,**kwargs):
   events.append('stop')
   if cleanup_fail:raise RuntimeError('fake-stop-failure')
  t.run=run;t.release=lambda owner:events.append('released')
  return t,events
 def test_import_failure_is_stopped_and_retryable_without_releasing_hold(self):
  t,e=self.fixture();j={'slug':'a','kind':'import','phase':'imported_stopped'};t.activate(j)
  self.assertEqual(e,['start','stop']);self.assertEqual(j['phase'],'imported_stopped');self.assertEqual(j['error'],'transfer_container_readiness_failed')
 def test_export_failure_preserves_previous_state(self):
  t,e=self.fixture();j={'slug':'a','kind':'export','phase':'complete'};t.activate(j)
  self.assertEqual(j['phase'],'complete');self.assertNotIn('released',e)
 def test_failed_stop_does_not_claim_safe_retry(self):
  t,e=self.fixture(cleanup_fail=True);j={'slug':'a','kind':'import','phase':'imported_stopped'}
  with self.assertRaises(RuntimeError):t.activate(j)
  self.assertEqual(j['phase'],'activating');self.assertNotIn('released',e)
 def test_success_releases_only_after_ready(self):
  t,e=self.fixture(fail=False);j={'slug':'a','kind':'export','phase':'complete','error':'old'};t.activate(j)
  self.assertEqual(e,['start','ready','released']);self.assertEqual(j['phase'],'activated');self.assertIsNone(j['error'])

if __name__=='__main__':unittest.main()
