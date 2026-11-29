"""Persistence boundaries and ambiguous admission; no external I/O."""
import copy,json,sys,tempfile,threading,time,unittest,uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from claude_async import Tasks
from claude_task_store import Store
from maintenance import MaintenanceGate

class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.folder=Path(self.temp.name);self.jobs={};self.starts=0;self.lock=threading.Lock()
        self.broker=SimpleNamespace(folder=self.folder,gate=MaintenanceGate(),registry=SimpleNamespace(get=lambda slug:{'owner':slug.upper()}),inspect=lambda owner:{'Id':owner,'State':{'Running':True,'StartedAt':'one'}})
        def command(broker,slug,op,body):
            with self.lock:
                ident=body['id']
                if op=='job-start':
                    self.starts+=1;self.jobs[ident]={'state':'running','cleanup_complete':False};return 200,{'id':ident}
                if ident not in self.jobs:return 409,{'error':'job_not_found'}
                if op=='job-cancel':self.jobs[ident].update(state='cancelled',cleanup_complete=True)
                return 200,copy.deepcopy(self.jobs[ident])
        self.patch=patch('claude_async.command',side_effect=command);self.patch.start();self.manager=Tasks(self.broker)
    def tearDown(self):self.manager.close();self.patch.stop();self.temp.cleanup()
    def wait(self,fn):
        until=time.monotonic()+5
        while time.monotonic()<until:
            if fn():return
            time.sleep(.03)
        self.fail('timed out')
    def restart(self):
        self.manager.close();self.broker.gate=MaintenanceGate();self.manager=Tasks(self.broker)
    def submit(self):return self.manager.create('a'*64,{'account':'a','prompt':'not persisted'})[1]['id']
    def test_running_restart_cancel_once(self):
        ident=self.submit();self.wait(lambda:self.starts==1);self.restart()
        self.assertEqual(self.manager.read('a'*64,ident,'status')[0],200)
        self.manager.read('a'*64,ident,'cancel');self.wait(lambda:self.manager.tasks[ident]['finished'])
        self.assertTrue(self.manager.read('a'*64,ident,'status')[1]['cleanup_complete']);self.assertEqual(self.starts,1)
    def test_completion_while_down_and_repeat_recovery(self):
        ident=self.submit();self.wait(lambda:self.starts==1);self.manager.close()
        self.jobs[ident].update(state='succeeded',cleanup_complete=True,result={'result':'exact\n你好','usage':{'input_tokens':2}})
        self.broker.gate=MaintenanceGate();self.manager=Tasks(self.broker);self.wait(lambda:self.manager.tasks[ident]['finished'])
        result=self.manager.read('a'*64,ident,'result')[1]['result'];self.restart()
        self.assertEqual(self.manager.read('a'*64,ident,'result')[1]['result'],result);self.assertEqual(self.starts,1)
        self.assertEqual(self.manager.read('b'*64,ident,'cancel')[0],404)
    def test_cancel_commit_survives_restart_before_delivery(self):
        ident=self.submit();self.wait(lambda:self.starts==1)
        with patch('claude_async.command',return_value=(503,{'error':'offline'})):
            self.manager.read('a'*64,ident,'cancel');self.manager.close()
        self.broker.gate=MaintenanceGate();self.manager=Tasks(self.broker);self.wait(lambda:self.manager.tasks[ident]['finished'])
        self.assertEqual(self.manager.read('a'*64,ident,'status')[1]['state'],'cancelled');self.assertEqual(self.starts,1)
    def record(self,phase):
        self.manager.close();ident=uuid.uuid4().hex
        t={'id':ident,'principal':'a'*64,'account':'a','owner':'A','created':time.time(),'updated':time.time(),'finished':None,'cancel':False,'phase':phase,'baseline':['A','one'] if phase=='dispatching' else None,'receipt':{'state':'starting','cleanup_complete':False,'result':None,'error':None}}
        db=Store(self.folder/'claude-tasks.sqlite');db.save(ident,t);db.close();self.broker.gate=MaintenanceGate();self.manager=Tasks(self.broker);return ident
    def test_prepared_never_dispatched_is_not_replayed(self):
        ident=self.record('prepared');self.wait(lambda:self.manager.tasks[ident]['finished']);v=self.manager.read('a'*64,ident,'status')[1]
        self.assertEqual(v['state'],'interrupted');self.assertTrue(v['cleanup_complete']);self.assertEqual(self.starts,0)
    def test_ambiguous_dispatch_missing_receipt_stays_unknown(self):
        ident=self.record('dispatching');self.wait(lambda:self.manager.tasks[ident]['receipt']['state']=='unavailable')
        self.restart();self.manager.read('a'*64,ident,'cancel');time.sleep(.1)
        v=self.manager.read('a'*64,ident,'status')[1]
        self.assertFalse(v['finished']);self.assertFalse(v['cleanup_complete']);self.assertEqual(self.starts,0)
        self.assertTrue(self.broker.gate.active)
    def test_disk_failure_does_not_ack_cancel_or_cleanup(self):
        ident=self.submit();self.wait(lambda:self.starts==1);t=self.manager.tasks[ident]
        with patch.object(self.manager.store,'save',side_effect=OSError('disk full')):
            with self.assertRaises(OSError):self.manager.read('a'*64,ident,'cancel')
            self.assertFalse(t['cancel'])
            with self.assertRaises(OSError):self.manager.update(t,state='succeeded',cleanup_complete=True)
            self.assertFalse(t['finished']);self.assertFalse(t['receipt']['cleanup_complete'])
    def test_private_store_single_owner_corruption_not_reset(self):
        with self.assertRaises(BlockingIOError):Store(self.folder/'claude-tasks.sqlite')
        self.assertEqual((self.folder/'claude-tasks.sqlite').stat().st_mode&0o777,0o600)
        self.manager.close();p=self.folder/'claude-tasks.sqlite';p.write_bytes(b'not a database')
        with self.assertRaises(Exception):Store(p)
        self.assertEqual(p.read_bytes(),b'not a database')
if __name__=='__main__':unittest.main(verbosity=2)
