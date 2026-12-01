"""Account switches reuse persisted CPA routing without touching container lifecycle."""
import json,sqlite3,sys,tempfile,threading,types,unittest
from pathlib import Path
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from account_metadata import Metadata
from account_registry import Registry
from broker import Broker,Handler
from dashboard import action
from maintenance import MaintenanceGate

def fixture(folder):
 b=object.__new__(Broker);b.folder=Path(folder);b.registry=Registry(b.folder)
 for slug in ('a','b'):b.registry.register(slug,slug.upper(),'mock-claude')
 b.metadata=Metadata(b.folder);b.offline_only=True;b.gate=MaintenanceGate()
 b.inspect=lambda owner:{'Id':'fictional-'+owner,'State':{'Status':'running'}}
 b.invoke=Mock(return_value=(200,{'authorized':True,'revision':0,'active_calls':1}))
 b.observe_backup_revision=lambda *args:None
 b.stopping=threading.Event()
 return b

class AccountSwitch(unittest.TestCase):
 def test_disabled_message_is_rejected_before_worker_execution(self):
  with tempfile.TemporaryDirectory() as root:
   b=fixture(root);b.db=Path(root)/'control.sqlite'
   with b.connect() as db:
    db.execute('CREATE TABLE attempts(id,run,owner,state,started,input_sha256,ingress_sha256,container,status,stop_reason,finished)')
   b.status=b._worker_status
   self.assertEqual(action(b,{'action':'account-disable','slug':'a'})[0],200)
   handler=object.__new__(Handler);handler.server=types.SimpleNamespace(broker=b);handler.path='/v1/messages'
   from account_registry import PROVIDERS
   model=PROVIDERS['mock-claude']['models'][0]
   handler.headers={'X-Test-Project':'a','X-Test-Request':'a'*32};handler.answer=Mock()
   body={'model':model,'messages':[{'role':'user','content':'fictional'}]}
   with patch('broker.subprocess.Popen') as worker:
    handler.execute_message(json.dumps(body).encode(),body);worker.assert_not_called()
   handler.answer.assert_called_once_with(503,{'error':{'message':'account_disabled'}})
   with b.connect() as db:self.assertEqual(db.execute('SELECT state,stop_reason FROM attempts').fetchone(),('not_dispatched','account_disabled'))
 def test_single_account_persists_and_does_not_interrupt_admitted_work(self):
  with tempfile.TemporaryDirectory() as root:
   b=fixture(root);b.metadata.patch_route('a',{'weight':7,'priority':3})
   with b.gate.request('A'):
    code,data=action(b,{'action':'account-disable','slug':'a'})
    self.assertEqual(code,200);self.assertTrue(data['disabled']);b.invoke.assert_not_called()
    self.assertEqual(b.gate.status('A')['admitted_requests'],1);self.assertFalse(b.stopping.is_set())
    self.assertEqual(b._worker_status('A')['reason'],'account_disabled')
    self.assertFalse(b._worker_status('A')['ready']);self.assertTrue(b._worker_status('B')['ready'])
   restored=Metadata(root);self.assertTrue(restored.route('a')['disabled'])
   self.assertEqual((restored.route('a')['weight'],restored.route('a')['priority']),(7,3))
   revision=restored.route('a')['revision']
   self.assertEqual(action(b,{'action':'account-disable','slug':'a'})[1]['revision'],revision)
   b.invoke.reset_mock();self.assertEqual(action(b,{'action':'account-enable','slug':'a'})[0],200);b.invoke.assert_not_called()
   self.assertTrue(b._worker_status('A')['ready'])
   b.invoke.return_value=(200,{'authorized':True,'dispatch_issue':'credential_expired'})
   self.assertFalse(b._worker_status('A')['ready'])
 def test_invalid_and_transfer_held_requests_do_not_change_route(self):
  with tempfile.TemporaryDirectory() as root:
   b=fixture(root)
   for body in ({'action':'account-disable','slug':'unknown'},{'action':'account-disable','slug':'../a'},{'action':'account-enable','slug':'a','disabled':False}):
    self.assertEqual(action(b,body)[0],400)
   b.transfers=types.SimpleNamespace(root=Path(root));(Path(root)/'hold-A.json').write_text('{}')
   self.assertEqual(action(b,{'action':'account-enable','slug':'a'})[0],409)
   self.assertFalse(b.metadata.route('a').get('disabled',False));b.invoke.assert_not_called()

if __name__=='__main__':unittest.main(verbosity=2)
