"""Offline transfer regression. Uses only fabricated accounts and temporary files."""
import copy, importlib.util, io, json, os, shutil, sys, tempfile, threading, time, unittest, uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'image')]
import account_transfer_archive as archive
from account_transfer import compatibility, Transfers
from retention import Store, retained, binding, read_json, write_json, digest
from bundle_io import SnapshotReader
import account_transfer_restore as restore
from maintenance import MaintenanceGate
from types import SimpleNamespace

class TransferTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.roots={k:self.root/k for k in archive.ROOTS}
  for p in self.roots.values():p.mkdir(mode=0o700)
  self.password='fictional-password-only';self.meta={'schema':1,'account':'A'}
  (self.roots['state']/'native-auth.json').write_text('fake-A-token')
  (self.roots['state']/'http-capture.key').write_bytes(b'fake-key-only')
  profile=self.roots['state']/'chromium-profile';profile.mkdir();(profile/'Preferences').write_text('{"fake":"A"}')
  (profile/'SingletonLock').symlink_to('/tmp/old-machine-lock')
  (self.roots['backup']/'checkpoint').write_bytes(b'fake-latest')
  (self.roots['network']/'config.json').write_text('{"proxy":"fake"}')
 def tearDown(self):self.tmp.cleanup()
 def packed(self):
  out=io.BytesIO();archive.pack(self.roots,self.meta,self.password,out);return out.getvalue()
 def test_complete_roundtrip_and_secrets_encrypted(self):
  raw=self.packed();self.assertNotIn(b'fake-A-token',raw);self.assertNotIn(b'fake-key-only',raw)
  dst=self.root/'restored';manifest=archive.unpack(io.BytesIO(raw),self.password,dst)
  for label,p in self.roots.items():
   for f in p.rglob('*'):
    if f.is_file() and not f.is_symlink():self.assertEqual(f.read_bytes(),(dst/label/f.relative_to(p)).read_bytes())
  self.assertEqual(manifest['omitted_volatile'],['state/chromium-profile/SingletonLock'])
  self.assertFalse((dst/'state/chromium-profile/SingletonLock').exists())
 def test_password_and_corruption_and_truncation_leave_no_output(self):
  raw=self.packed()
  for index,(value,password) in enumerate([(raw,'wrong-password-only'),(raw[:-5],self.password),(raw[:-30]+bytes([raw[-30]^1])+raw[-29:],self.password)]):
   dst=self.root/('bad'+str(index))
   with self.assertRaises(Exception):archive.unpack(io.BytesIO(value),password,dst)
   self.assertFalse(dst.exists());self.assertFalse(list(self.root.glob('.transfer-*')))
 def test_existing_destination_untouched(self):
  dst=self.root/'existing';dst.mkdir();(dst/'keep').write_text('B')
  with self.assertRaisesRegex(ValueError,'destination_exists'):archive.unpack(io.BytesIO(self.packed()),self.password,dst)
  self.assertEqual((dst/'keep').read_text(),'B')
 def test_unsafe_symlinks_rejected(self):
  (self.roots['state']/'unsafe').symlink_to('/etc/passwd')
  with self.assertRaisesRegex(ValueError,'unsafe_file'):self.packed()
 def test_size_limit(self):
  old=archive.MAX_EXPANDED
  try:
   archive.MAX_EXPANDED=2
   with self.assertRaisesRegex(ValueError,'expanded_limit'):self.packed()
  finally:archive.MAX_EXPANDED=old
 def test_randomized_encryption(self):self.assertNotEqual(self.packed(),self.packed())
 def test_safe_paths(self):
  for name in ['../a','/state/a','state/../../x','state/./x','foreign/a','state\\x']:
   with self.assertRaises(ValueError):archive.safe_name(name)
 def test_runtime_changes_are_explicit(self):
  old={'architecture':'aarch64','timezone':'Europe/London','worker_sha256':'a'}
  new={**old,'architecture':'x86_64','worker_sha256':'b'}
  self.assertEqual(set(compatibility(old,new)),{'architecture','worker_sha256'})
  with self.assertRaisesRegex(ValueError,'locale_change'):compatibility(old,{**new,'timezone':'UTC'})
 def test_gate_drains_a_without_blocking_b(self):
  gate=MaintenanceGate()
  with gate.request('A'):
   gate.blocked.add('A')
   self.assertEqual(gate.status('A')['admitted_requests'],1)
   with self.assertRaises(ValueError):
    with gate.request('A'):pass
   with gate.request('B'):self.assertEqual(gate.status('B')['admitted_requests'],1)
  self.assertEqual(gate.status('A')['admitted_requests'],0)
 def test_transfer_restart_preserves_holds(self):
  f=self.root/'controller';f.mkdir();(f/'transfers').mkdir()
  ident=uuid.uuid4().hex;d=f/'transfers'/ident;d.mkdir()
  write_json(d/'job.json',{'id':ident,'phase':'exporting','kind':'export'})
  write_json(f/'transfers/hold-A.json',{'owner':'A','job':ident})
  broker=SimpleNamespace(folder=f,gate=MaintenanceGate())
  manager=Transfers(broker,[])
  self.assertTrue(broker.gate.status('A')['maintenance'])
  self.assertEqual(manager.load(ident)['phase'],'interrupted')
  self.assertFalse(broker.gate.status('B')['maintenance'])
 def test_upload_rejects_offsets_and_replays(self):
  b=SimpleNamespace(folder=self.root/'control',gate=MaintenanceGate());b.folder.mkdir()
  manager=Transfers(b,[]);code,job=manager.action({'action':'transfer-upload','bytes':4});self.assertEqual(code,201)
  import base64
  chunk={'action':'transfer-upload-chunk','id':job['id'],'offset':0,'data':base64.b64encode(b'1234').decode()}
  self.assertEqual(manager.action(chunk)[1]['received'],4)
  self.assertEqual(manager.action(chunk)[1]['received'],4)
  chunk['data']=base64.b64encode(b'bad!').decode()
  with self.assertRaisesRegex(ValueError,'chunk_invalid'):manager.action(chunk)

class RestoreTests(unittest.TestCase):
 def test_cross_architecture_preserves_auth_browser_and_samples(self):
  with tempfile.TemporaryDirectory() as folder:
   p=Path(folder);stage=p/'stage';stage.mkdir(mode=0o700)
   for name in ['state','backup','network']:(stage/name).mkdir(mode=0o700)
   runtime={'architecture':'aarch64','os_release_sha256':'old-os','browser_sha256':'old-browser','worker_sha256':'old-worker','timezone':'Europe/London'}
   owner='A';eid=str(uuid.uuid4());expected=binding(owner,eid,runtime)
   with retained(stage/'state',expected) as store:
    store.initialize()
    config=b'{"owner":"A","timezone":"Europe/London","language":"en-US"}'
    (stage/'state/network-config.json').write_bytes(config);(stage/'state/network-config.json').chmod(0o600)
    write_json(stage/'state/native-auth.json',{'owner':'A','revision':7,'access_token':'fake-A-only'})
    (stage/'state/http-samples').mkdir(mode=0o700);(stage/'state/http-samples/example.enc').write_bytes(b'fake-encrypted-sample');(stage/'state/http-samples/example.enc').chmod(0o600)
    (stage/'state/http-capture.key').write_bytes(b'fake-key');(stage/'state/http-capture.key').chmod(0o600)
    (stage/'state/chromium-profile/Preferences').write_text('{"fake":"browser-A"}');(stage/'state/chromium-profile/Preferences').chmod(0o600)
    store.snapshot(stage/'backup','initial');store.snapshot(stage/'backup','authorized')
   (stage/'backup/credentials').mkdir(mode=0o700)
   write_json(stage/'backup/credentials/binding.json',expected)
   write_json(stage/'backup/credentials/latest.json',{'environment_id':eid,'record':{'owner':'A','revision':6}})
   (stage/'network/config.json').write_bytes(config)
   write_json(stage/'manifest.json',{'metadata':{'credential_floor':{'revision':7}}})
   import hashlib
   old={'owner':'A','environment_id':eid,'runtime':runtime,'image':'old-image','network_config_sha256':hashlib.sha256(config).hexdigest(),'account_definition':{'slug':'a','owner':'A','provider':'mock-claude'}}
   new={**old,'runtime':{**runtime,'architecture':'x86_64','browser_sha256':'new-browser','worker_sha256':'new-worker'},'image':'new-image'}
   targets={label:p/('new-'+label) for label in archive.ROOTS}
   for t in targets.values():t.mkdir(mode=0o700)
   from unittest.mock import patch
   # Ownership is separately checked in the Docker integration; keep this unit test portable.
   with patch.object(restore.os,'chown'):
    proof=restore.restore({'old':old,'new':new,'snapshot':'authorized'},stage,targets)
   self.assertTrue(proof['credential_bytes_unchanged'])
   for name in ['native-auth.json','http-capture.key','http-samples/example.enc','chromium-profile/Preferences']:
    self.assertEqual((stage/'state'/name).read_bytes(),(targets['state']/name).read_bytes())
   self.assertEqual(read_json(targets['backup']/'credentials/latest.json')['record']['revision'],7)
   self.assertEqual(read_json(stage/'state/retention.json')['runtime']['architecture'],'aarch64')
   self.assertEqual(read_json(targets['state']/'retention.json')['runtime']['architecture'],'x86_64')
   SnapshotReader(binding(owner,eid,new['runtime'])).verify_snapshot(targets['backup']/'authorized')

if __name__=='__main__':unittest.main(verbosity=2)
