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
   invoke=lambda owner,path,body:(200,{'active_calls':0,'refreshing':False,'account_updating':False,'authorization_pending':False,'capture_audit':{'count_control_version':1}}),
   inspect=lambda owner:{'Id':owner,'State':{'Status':'running'}})
  self.service=CaptureConsole(self.broker,self.run_program);self.broker.capture_console=self.service
 def tearDown(self):
  for entry in self.service.raw_exports.values():entry['timer'].cancel()
  self.tmp.cleanup()
 def run_program(self,container,payload):
  self.calls.append((container,payload))
  code=PROGRAM.replace("Path('/state')",'Path('+repr(str(self.states[container]))+')').replace("'/opt/native'",repr(str(ROOT/'image')))
  p=subprocess.run([sys.executable,'-B','-c',code],input=json.dumps(payload),text=True,capture_output=True,timeout=10)
  if p.returncode:raise ValueError(json.loads(p.stdout).get('error','capture_not_ready_or_unreadable'))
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
 def original(self,slug='a',kind='raw'):
  code,prep=self.ask('capture-'+kind+'-prepare',slug,sample_id=SID);self.assertEqual(code,200)
  parts=[];offset=0
  while offset is not None:
   code,v=self.ask('capture-'+kind+'-read',slug,sample_id=SID,offset=offset,sha256=prep['sha256']);self.assertEqual(code,200)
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
 def test_original_bodies_are_separate_from_download_and_not_persisted(self):
  self.fixture(large=True);prep,raw,value=self.original(kind='body')
  self.assertEqual(value['source'],'captured_original_bodies');self.assertFalse(value['redacted'])
  self.assertIn('CLIENT_SECRET',value['request']['text']);self.assertIn('REPLY_SECRET',value['response']['text'])
  self.assertNotIn('TOKEN_SECRET',raw.decode());self.assertNotIn('COOKIE_SECRET',raw.decode())
  self.assertGreater(prep['bytes'],CHUNK)
  self.assertEqual(self.ask('capture-body-read','b',sample_id=SID,offset=0,sha256=prep['sha256'])[0],409)
  self.assertEqual(self.ask('capture-raw-read',sample_id=SID,offset=0,sha256=prep['sha256'])[0],409)
  for p in self.service.root.rglob('*'):
   if p.is_file():self.assertNotIn(b'CLIENT_SECRET',p.read_bytes())
  self.service.clock=lambda:time.time()+301
  self.assertEqual(self.ask('capture-body-read',sample_id=SID,offset=0,sha256=prep['sha256'])[0],409)
 def test_original_body_decoding_empty_sse_binary_and_limits(self):
  import gzip,zlib
  seal=self.fixture();sys.path.insert(0,str(ROOT/'image'));import http_archive
  root=self.states['A'];folder=root/'http-samples'/('a'*24)/'0001';key=(root/'http-capture.key').read_bytes()
  def response(raw,encoding='',complete=True):
   meta=json.loads(http_archive.decrypt(folder/'response.json.enc',key));meta.update(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),complete=complete)
   meta['headers'].pop('Content-Encoding',None)
   if encoding:meta['headers']['Content-Encoding']=[encoding]
   seal(folder/'response.json.enc',json.dumps(meta).encode());seal(folder/'response.bin.enc',raw)
   return self.original(kind='body')[2]['response']
  message='event: content_block_delta\ndata: {"text":"真实文本 <script>example</script>"}\n\n'
  for name,raw in [('gzip',gzip.compress(message.encode())),('deflate',zlib.compress(message.encode())),('gzip, deflate',zlib.compress(gzip.compress(message.encode())))]:
   value=response(raw,name,False);self.assertTrue(value['available']);self.assertEqual(value['text'],message);self.assertEqual(value['format'],'sse');self.assertFalse(value['complete'])
  self.assertEqual(response(b'')['format'],'empty')
  self.assertEqual(response(b'\xff\x00')['reason'],'body_not_utf8')
  self.assertEqual(response(b'broken','gzip')['reason'],'body_decode_failed')
  self.assertEqual(response(b'encoded','unknown')['reason'],'body_encoding_unsupported')
  self.assertEqual(response(gzip.compress(b'x'*(4*1024*1024+1)),'gzip')['reason'],'body_preview_too_large')
  import ctypes.util
  value=response(bytes.fromhex('0b058068656c6c6f20776f726c6403'),'br')
  if ctypes.util.find_library('brotlidec'):self.assertEqual(value['text'],'hello world')
  else:self.assertEqual(value['reason'],'body_encoding_unavailable')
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
 def test_prune_keeps_one_across_all_pages_and_clears_only_account_cache(self):
  import shutil
  self.fixture();self.fixture('B');self.ask('capture-prepare',sample_id=SID);self.original();self.original('b')
  state=self.states['A'];key=(state/'http-capture.key').read_bytes()
  for name in ('native-auth.json','environment.json'):(state/name).write_text('preserve-'+name)
  base=state/'http-samples';archive=base/('a'*24)
  for i in range(2,35):shutil.copytree(archive/'0001',archive/format(i,'04x'))
  newer=base/('b'*24);shutil.copytree(archive,newer);os.utime(archive,(1000,1000));os.utime(newer,(2000,2000))
  expected='b'*24+'-0022';self.assertEqual(self.ask('capture-list',offset=0)[1]['samples'][0]['sample_id'],expected)
  code,value=self.ask('capture-prune',confirm=True,keep_latest=1);self.assertEqual(code,200,value)
  self.assertEqual(value['deleted'],67);self.assertEqual(value['kept_sample_id'],expected)
  self.assertEqual([r['sample_id'] for r in self.ask('capture-list',offset=0)[1]['samples']],[expected])
  self.assertEqual(len(self.ask('capture-list','b',offset=0)[1]['samples']),1)
  self.assertEqual((state/'http-capture.key').read_bytes(),key)
  for name in ('native-auth.json','environment.json'):self.assertEqual((state/name).read_text(),'preserve-'+name)
  _,_,scope=self.service.binding('a');self.assertEqual(list(self.service.folder(scope).iterdir()),[])
  self.assertFalse(any(k[0]==scope for k in self.service.raw_exports));self.assertEqual(len(self.service.raw_exports),1)
  self.assertEqual(self.ask('capture-prune',confirm=True,keep_latest=1)[1]['deleted'],0)
 def test_prune_confirmation_busy_active_and_unknown_guards(self):
  self.fixture()
  for values in [{'confirm':False,'keep_latest':1},{'confirm':True,'keep_latest':0},{'confirm':True,'keep_latest':True},{'confirm':True,'keep_latest':2}]:self.assertEqual(self.ask('capture-prune',**values)[0],409)
  with self.broker.gate.request('A'):
   self.assertEqual(self.ask('capture-prune',confirm=True,keep_latest=1)[0],409)
   self.assertEqual(self.ask('capture-prune','b',confirm=True,keep_latest=1)[0],200)
  healthy=self.broker.invoke
  for key in ('active_calls','refreshing','account_updating','authorization_pending'):
   self.broker.invoke=lambda *args,key=key:(200,dict(healthy(*args)[1],**{key:1 if key=='active_calls' else True}))
   self.assertEqual(self.ask('capture-prune',confirm=True,keep_latest=1)[1]['error'],'capture_cleanup_busy')
  self.broker.invoke=lambda *args:(200,{})
  self.assertEqual(self.ask('capture-prune',confirm=True,keep_latest=1)[1]['error'],'capture_cleanup_state_unknown')
  self.broker.invoke=healthy;self.ask('capture-set',enabled=True,request_limit=1)
  self.assertEqual(self.ask('capture-prune',confirm=True,keep_latest=1)[1]['error'],'capture_cleanup_active')
  self.assertTrue((self.states['A']/'http-samples'/('a'*24)/'0001').exists())
 def test_prune_rejects_symlinks_before_deletion_and_empty_is_safe(self):
  self.assertEqual(self.ask('capture-prune',confirm=True,keep_latest=1)[1]['retained'],0)
  self.fixture();base=self.states['A']/'http-samples';target=self.root/'keep';target.mkdir();(target/'data').write_text('untouched')
  (base/('b'*24)).symlink_to(target,target_is_directory=True)
  self.assertEqual(self.ask('capture-prune',confirm=True,keep_latest=1)[0],409)
  self.assertTrue((base/('a'*24)/'0001').exists());self.assertEqual((target/'data').read_text(),'untouched')
if __name__=='__main__':unittest.main(verbosity=2)
