"""Fake A/B; run the actual container program against private local fixtures."""
import base64, hashlib, json, os, subprocess, sys, tempfile, time, types, unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from capture_console import CaptureConsole,PROGRAM,CHUNK
from maintenance import MaintenanceGate
from dashboard import action

SID='a'*24+'-0001'
class CaptureTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.calls=[]
  self.environments={'A':'env-a','B':'env-b'};self.windows={};self.states={}
  for owner in self.environments:
   p=self.root/owner;p.mkdir(mode=0o700);self.states[owner]=p
  self.broker=types.SimpleNamespace(folder=self.root,gate=MaintenanceGate(),
   registry=types.SimpleNamespace(get=lambda slug: {} if slug in ('a','b') else (_ for _ in ()).throw(ValueError('account_not_registered'))),
   protection=types.SimpleNamespace(control=types.SimpleNamespace(load=lambda owner:{'environment_id':self.environments[owner],'container':owner})),
   invoke=lambda owner,path,body:(200,{'capture_audit':{'count_control_version':1}}),
   inspect=lambda owner:{'Id':owner,'State':{'Status':'running'}})
  self.service=CaptureConsole(self.broker,self.run_program);self.broker.capture_console=self.service
 def tearDown(self):
  for entry in self.service.raw_exports.values():entry['timer'].cancel()
  self.tmp.cleanup()
 def run_program(self,container,payload):
  self.calls.append((container,payload))
  code=PROGRAM.replace("Path('/state')",'Path('+repr(str(self.states[container]))+')').replace("'/opt/native'",repr(str(ROOT/'image')))
  p=subprocess.run([sys.executable,'-B','-c',code],input=json.dumps(payload),text=True,capture_output=True,timeout=10)
  if p.returncode:raise ValueError('capture_not_ready_or_unreadable')
  return json.loads(p.stdout)
 def ask(self,op,slug='a',**kw):return action(self.broker,dict(action=op,slug=slug,**kw))
 def fixture(self,owner='A',complete=True,large=False):
  from cryptography.hazmat.primitives.ciphers.aead import AESGCM
  import struct
  root=self.states[owner];base=root/'http-samples'/('a'*24);folder=base/'0001';folder.mkdir(parents=True,mode=0o700)
  key=os.urandom(32);(root/'http-capture.key').write_bytes(key);(root/'http-capture.key').chmod(0o600)
  def seal(path,raw):
   blocks=[]
   for data in [raw[i:i+4096] for i in range(0,len(raw),4096)]+[b'']:
    nonce=os.urandom(12);v=nonce+AESGCM(key).encrypt(nonce,data,path.name.encode());blocks.append(struct.pack('>I',len(v))+v)
   path.write_bytes(b'CPAENC1\n'+b''.join(blocks));path.chmod(0o600)
  body=json.dumps({'messages':[{'role':'user','content':'CLIENT_SECRET'}],'metadata':{'user_id':'ACCOUNT_SECRET'}}).encode()
  reply=json.dumps({'type':'message','content':[{'type':'text','text':'REPLY_SECRET'}]* (3000 if large else 1),'stop_reason':'end_turn'}).encode()
  before={'User-Agent':['private-before'],'Authorization':['Bearer TOKEN_SECRET']}
  headers={'User-Agent':['claude-cli/2.1.331 (external, sdk-cli)'],'Authorization':['Bearer TOKEN_SECRET'],'Content-Type':['application/json']}
  q={'archive_id':'a'*24,'exchange':'0001','method':'POST','url':'https://api.anthropic.com/v1/messages','headers':headers,'wire_headers':[{'name':k,'values':v} for k,v in headers.items()], 'before_override':{'headers':before,'close':False},'close':False,'complete':True,'bytes':len(body),'sha256':hashlib.sha256(body).hexdigest(),'write_succeeded':True}
  r={'archive_id':'a'*24,'exchange':'0001','status':200 if complete else 403,'headers':{'Content-Type':['application/json'],'Set-Cookie':['COOKIE_SECRET']},'complete':complete,'bytes':len(reply),'sha256':hashlib.sha256(reply).hexdigest()}
  for name,data in [('request.json.enc',json.dumps(q).encode()),('response.json.enc',json.dumps(r).encode()),('request.bin.enc',body),('response.bin.enc',reply)]:seal(folder/name,data)
  return seal
 def original(self,slug='a'):
  code,prep=self.ask('capture-raw-prepare',slug,sample_id=SID);self.assertEqual(code,200)
  parts=[];offset=0
  while offset is not None:
   code,v=self.ask('capture-raw-read',slug,sample_id=SID,offset=offset,sha256=prep['sha256']);self.assertEqual(code,200)
   parts.append(base64.b64decode(v['data']));offset=v['next_offset']
  raw=b''.join(parts);self.assertEqual(hashlib.sha256(raw).hexdigest(),prep['sha256'])
  return prep,raw,json.loads(raw)
 def test_original_preserves_headers_bodies_and_keeps_preview_sanitized(self):
  self.fixture(large=True)
  self.assertEqual(self.ask('capture-prepare',sample_id=SID)[0],200)
  prep,raw,value=self.original()
  self.assertGreater(prep['bytes'],CHUNK);self.assertFalse(value['redacted'])
  for secret in ['TOKEN_SECRET','CLIENT_SECRET','REPLY_SECRET','COOKIE_SECRET','ACCOUNT_SECRET']:self.assertIn(secret.encode(),raw)
  self.assertEqual(value['request']['metadata']['before_override']['headers']['User-Agent'],['private-before'])
  self.assertEqual(value['request']['metadata']['headers']['User-Agent'],['claude-cli/2.1.331 (external, sdk-cli)'])
  for kind in ('request','response'):
   body=value[kind]['body'];original=base64.b64decode(body['base64']);self.assertEqual(hashlib.sha256(original).hexdigest(),body['sha256']);self.assertEqual(original,body['utf8'].encode());self.assertEqual(len(original),body['bytes'])
  for path in self.service.root.rglob('*'):
   if path.is_file():
    for secret in [b'TOKEN_SECRET',b'CLIENT_SECRET',b'REPLY_SECRET',b'COOKIE_SECRET',b'ACCOUNT_SECRET']:self.assertNotIn(secret,path.read_bytes())
  self.assertEqual(self.ask('capture-raw-read','b',sample_id=SID,offset=0,sha256=prep['sha256'])[0],409)
  self.assertEqual(self.ask('capture-raw-read',sample_id=SID,offset=0,sha256='0'*64)[0],409)
  self.service.clock=lambda:time.time()+301
  self.assertEqual(self.ask('capture-raw-read',sample_id=SID,offset=0,sha256=prep['sha256'])[0],409)
 def test_original_binary_and_stage_bytes(self):
  seal=self.fixture();sys.path.insert(0,str(ROOT/'image'));import http_archive
  root=self.states['A'];folder=root/'http-samples'/('a'*24)/'0001';key=(root/'http-capture.key').read_bytes()
  data=b'\x00\xffcompressed-or-binary\x01';meta=json.loads(http_archive.decrypt(folder/'response.json.enc',key));meta.update(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
  seal(folder/'response.json.enc',json.dumps(meta).encode());seal(folder/'response.bin.enc',data)
  original=b'{"system":"unaltered system","messages":[],"metadata":{"user_id":"original-user"}}'
  for path,stage in [(folder.parent/'ingress.json.enc','worker_ingress'),(folder/'native-request.json.enc','native_prepared')]:
   seal(path,json.dumps({'archive_id':'a'*24,'stage':stage,'body':base64.b64encode(original).decode(),'sha256':hashlib.sha256(original).hexdigest(),'headers':{'Authorization':['Bearer TOKEN_SECRET']}}).encode())
  _,_,v=self.original();self.assertEqual(base64.b64decode(v['response']['body']['base64']),data);self.assertNotIn('utf8',v['response']['body'])
  for stage in ('worker_ingress','native_prepared'):
   self.assertEqual(base64.b64decode(v['stages'][stage]['body']),original);self.assertEqual(v['stages'][stage]['headers']['Authorization'],['Bearer TOKEN_SECRET'])
 def test_original_partial_and_corrupt_records(self):
  self.fixture(complete=False);_,_,v=self.original();self.assertFalse(v['completeness']['response'])
  p=self.states['A']/'http-samples'/('a'*24)/'0001'/'request.bin.enc';p.write_bytes(p.read_bytes()[:-4])
  self.assertEqual(self.ask('capture-raw-prepare',sample_id=SID)[0],409)
 def test_count_start_stop_exhaustion_and_restart(self):
  code,v=self.ask('capture-set',enabled=True,request_limit=3);self.assertEqual(code,200);self.assertTrue(v['window']['active'])
  self.assertEqual(v['window']['claimed'],0)
  self.assertFalse(self.ask('capture-list','b',offset=0)[1]['window']['enabled'])
  self.assertEqual(self.ask('capture-set',enabled=True,request_limit=5)[0],409)
  p=self.states['A']/'capture-window.json';current=json.loads(p.read_text());current['claimed']=1;p.write_text(json.dumps(current))
  self.broker.capture_console=CaptureConsole(self.broker,self.run_program)
  state=self.ask('capture-list',offset=0)[1]['window'];self.assertTrue(state['active']);self.assertEqual(state['claimed'],1)
  code,v=self.ask('capture-set',enabled=False,request_limit=3);self.assertEqual(code,200);self.assertFalse(v['window']['active']);self.assertEqual(v['window']['claimed'],1)
  self.assertEqual(v['window']['stop_reason'],'manual')
  self.assertEqual(self.ask('capture-set',enabled=True,request_limit=2)[0],200)
  current=json.loads(p.read_text());current.update(claimed=2,enabled=False,stop_reason='count_reached');p.write_text(json.dumps(current))
  state=self.ask('capture-list',offset=0)[1]['window'];self.assertFalse(state['active']);self.assertEqual(state['claimed'],2)
 def test_legacy_expiry_and_old_worker_reject_start(self):
  p=self.states['A']/'capture-window.json';p.write_text(json.dumps({'enabled':True,'expires':int(time.time())-1}));p.chmod(0o600)
  self.assertFalse(self.ask('capture-list',offset=0)[1]['window']['active'])
  self.broker.invoke=lambda *args:(200,{'capture_audit':{}})
  code,v=self.ask('capture-set',enabled=True,request_limit=1);self.assertEqual(code,409);self.assertEqual(v['error'],'capture_count_upgrade_required')
  self.assertEqual(self.ask('capture-set',enabled=False,request_limit=1)[0],200)
 def test_export_headers_body_redaction_and_chunk_integrity(self):
  self.fixture(large=True);rows=self.ask('capture-list',offset=0)[1]['samples'];self.assertEqual(rows[0]['sample_id'],SID)
  code,prep=self.ask('capture-prepare',sample_id=SID);self.assertEqual(code,200);self.assertGreater(prep['bytes'],CHUNK)
  parts=[];offset=0
  while offset is not None:
   code,v=self.ask('capture-read',sample_id=SID,offset=offset,sha256=prep['sha256']);self.assertEqual(code,200);self.assertLess(len(json.dumps(v)),100000)
   parts.append(base64.b64decode(v['data']));offset=v['next_offset']
  raw=b''.join(parts);self.assertEqual(hashlib.sha256(raw).hexdigest(),prep['sha256']);sample=json.loads(raw)
  self.assertTrue(sample['header_comparison']['available']);self.assertTrue(sample['completeness']['response'])
  for secret in [b'TOKEN_SECRET',b'CLIENT_SECRET',b'ACCOUNT_SECRET',b'COOKIE_SECRET',b'REPLY_SECRET']:self.assertNotIn(secret,raw)
  self.assertEqual(self.ask('capture-read','b',sample_id=SID,offset=0,sha256=prep['sha256'])[0],409)
  self.assertEqual(self.ask('capture-read',sample_id=SID,offset=0,sha256='0'*64)[0],409)
  self.assertEqual(self.ask('capture-list',offset=0)[1]['samples'][0]['review']['status'],200)
 def test_partial_and_unsealed_samples_not_claimed_complete(self):
  self.fixture(complete=False);self.assertEqual(self.ask('capture-prepare',sample_id=SID)[0],200)
  _,_,scope=self.service.binding('a');s=json.loads((self.service.folder(scope)/(SID+'.json')).read_text());self.assertFalse(s['completeness']['response'])
  p=self.states['A']/'http-samples'/('a'*24)/'0001'/'response.bin.enc';p.write_bytes(p.read_bytes()[:-3])
  self.assertEqual(self.ask('capture-prepare',sample_id=SID)[0],409)
 def test_input_boundaries_maintenance_and_symlinks(self):
  for extra in [dict(enabled='true',request_limit=300),dict(enabled=True,request_limit=0),dict(enabled=True,request_limit=True),dict(enabled=True,request_limit=99999)]:self.assertEqual(self.ask('capture-set',**extra)[0],409)
  for sid in ['../private','a'*24+'/0001','a'*24+'-../../x']:self.assertEqual(self.ask('capture-prepare',sample_id=sid)[0],409)
  self.assertEqual(self.ask('capture-list',offset=-1)[0],409)
  self.assertEqual(self.ask('capture-list','../a',offset=0)[0],409)
  self.assertFalse(self.calls)
  with self.broker.gate.maintenance('A'):self.assertEqual(self.ask('capture-set',enabled=True,request_limit=300)[0],409)
  target=self.root/'untouched';target.write_text('original');target.chmod(0o600);(self.states['A']/'capture-window.json').symlink_to(target)
  self.assertEqual(self.ask('capture-set',enabled=True,request_limit=300)[0],409);self.assertEqual(target.read_text(),'original')
 def test_environment_rebind_and_busy_isolation(self):
  self.fixture();_,prep=self.ask('capture-prepare',sample_id=SID);self.environments['A']='new-environment'
  self.assertEqual(self.ask('capture-read',sample_id=SID,offset=0,sha256=prep['sha256'])[0],409)
  with self.service.lock('A'):
   self.assertEqual(self.ask('capture-list',offset=0)[0],409)
   self.assertEqual(self.ask('capture-list','b',offset=0)[0],200)
if __name__=='__main__':unittest.main(verbosity=2)
