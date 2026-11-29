"""Coordinator tests without Docker, models or accounts."""
import sys,time,threading,unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from claude_async import Tasks
from maintenance import MaintenanceGate

class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();
        self.gate=MaintenanceGate();self.jobs={};self.release=threading.Event();self.started=threading.Event()
        self.broker=SimpleNamespace(folder=Path(self.temp.name),gate=self.gate,registry=SimpleNamespace(get=lambda slug:{'owner':slug.upper()}),inspect=lambda owner:{'Id':owner,'State':{'Running':True,'StartedAt':'one'}})
        self.manager=Tasks(self.broker)
        def command(broker,slug,op,body):
            if op=='job-start':
                self.jobs[body['id']]={'state':'running','cleanup_complete':False};self.started.set();return 200,{'id':body['id']}
            value=self.jobs[body['id']]
            if op=='job-cancel':value.update(state='cleaning',cleanup_complete=False)
            if self.release.is_set():value.update(state='cancelled' if op=='job-cancel' else 'succeeded',cleanup_complete=True,result={'result':'OK'})
            return 200,dict(value)
        self.patch=patch('claude_async.command',side_effect=command);self.patch.start()
    def tearDown(self):
        self.release.set()
        until=time.monotonic()+3
        while self.gate.active and time.monotonic()<until:time.sleep(.03)
        self.manager.close();self.patch.stop();self.temp.cleanup()
    def create(self):return self.manager.create('a'*64,{'account':'a','prompt':'x'})
    def wait(self,fn):
        until=time.monotonic()+4
        while time.monotonic()<until:
            if fn():return
            time.sleep(.03)
        self.fail('timed out')
    def test_immediate_accept_cancel_ack_and_maintenance(self):
        code,t=self.create();self.assertEqual(code,202);self.assertTrue(self.started.wait(2));ident=t['id']
        self.assertFalse(t['cleanup_complete']);self.assertEqual(self.gate.active,{'A':1})
        self.assertEqual(self.manager.read('b'*64,ident,'status')[0],404)
        self.assertEqual(self.manager.read('a'*64,ident,'result')[0],202)
        code,t=self.manager.read('a'*64,ident,'cancel');self.assertEqual(code,202);self.assertTrue(t['cancel_requested']);self.assertFalse(t['cleanup_complete'])
        self.assertEqual(self.create()[0],409)
        self.release.set();self.wait(lambda:not self.gate.active)
        code,t=self.manager.read('a'*64,ident,'result');self.assertEqual(code,200);self.assertTrue(t['cleanup_complete']);self.assertEqual(t['state'],'cancelled')
        self.assertEqual(self.manager.read('a'*64,ident,'cancel')[0],200)
    def test_transport_failure_does_not_claim_cleanup(self):
        code,t=self.create();self.assertTrue(self.started.wait(2))
        with patch('claude_async.command',return_value=(503,{'error':'unreachable'})):
            self.wait(lambda:self.manager.read('a'*64,t['id'],'status')[1]['state']=='unavailable')
            value=self.manager.read('a'*64,t['id'],'status')[1]
            self.assertFalse(value['cleanup_complete']);self.assertFalse(value['finished']);self.assertTrue(self.gate.active)
    def test_expiry_and_invalid_requests(self):
        self.assertEqual(self.manager.create('a'*64,{'account':'a','prompt':'x','env':{}})[0],400)
        _,t=self.create();self.release.set();self.wait(lambda:not self.gate.active)
        self.manager.tasks[t['id']]['finished']=time.time()-86401
        self.assertEqual(self.manager.read('a'*64,t['id'],'status')[0],404)
    def test_capacity_keeps_just_completed_receipt_until_next_admission(self):
        self.manager.LIMIT=1
        _,t=self.create();self.release.set();self.wait(lambda:not self.gate.active)
        self.assertEqual(self.manager.read('a'*64,t['id'],'result')[0],200)
        code,next_task=self.create();self.assertEqual(code,202)
        self.wait(lambda:not self.gate.active)
        self.assertEqual(self.manager.read('a'*64,t['id'],'status')[0],404)
        self.assertEqual(self.manager.read('a'*64,next_task['id'],'result')[0],200)
    def test_container_restart_confirms_interruption(self):
        _,t=self.create();self.assertTrue(self.started.wait(2))
        self.broker.inspect=lambda owner:{'Id':owner,'State':{'Running':True,'StartedAt':'two'}}
        with patch('claude_async.command',return_value=(409,{'error':'job_not_found'})):
            self.wait(lambda:not self.gate.active)
        value=self.manager.read('a'*64,t['id'],'status')[1]
        self.assertEqual(value['state'],'interrupted');self.assertTrue(value['cleanup_complete'])
if __name__=='__main__':unittest.main(verbosity=2)
