"""Real controller/HTTP/volume transfer A→new controller; fake upstream only."""
import base64,hashlib,http.client,json,os,socket,ssl,subprocess,sys,tempfile,time,uuid
from pathlib import Path
from urllib.parse import urlsplit
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lab_support import ROOT,CLI,docker,stop
from tests.refresh_usage_chain import AUTHORIZE

def wait(fn,seconds=150):
 end=time.monotonic()+seconds;last=None
 while time.monotonic()<end:
  try:
   last=fn()
   if last:return last
  except (OSError,ValueError,subprocess.SubprocessError):pass
  time.sleep(.25)
 raise AssertionError('timeout: '+str(last))

class Client:
 def __init__(self,state):
  value=json.loads((state/'launch.json').read_text());self.ui=urlsplit(value['management_url']);self.api=urlsplit(value['api_base']);self.key=Path(value['api_key_file']).read_text().strip();self.state=state
 def call(self,action,**body):
  c=http.client.HTTPConnection('127.0.0.1',self.ui.port,timeout=180)
  try:
   c.request('POST','/v8/management/account-environments/action',json.dumps(dict(action=action,**body)),{'Authorization':'Bearer '+self.key,'Content-Type':'application/json','Origin':'http://127.0.0.1:'+str(self.ui.port)})
   r=c.getresponse();result=json.loads(r.read());assert r.status in (200,201,202),(action,r.status,result);return result
  finally:c.close()
 def card(self,owner):return json.loads((self.state/'broker-private/environments'/(owner+'.json')).read_text())
 def worker(self,owner,path,body=None):
  p=subprocess.run(CLI+['exec','--user','1001:1001','-i',self.card(owner)['container'],'/opt/native/worker','call'],input=json.dumps({'path':path,'body':body or {}})+'\n',capture_output=True,text=True,check=True)
  frames=[json.loads(x) for x in p.stdout.splitlines()];raw=b''.join(base64.b64decode(x['body']) for x in frames if 'body'in x);return frames[0]['status'],json.loads(raw)
 def model(self,owner):
  c=http.client.HTTPConnection('127.0.0.1',self.api.port,timeout=60)
  try:
   c.request('POST','/v1/messages',json.dumps({'model':'claude-opus-5-5','max_tokens':16,'messages':[{'role':'user','content':'transfer-test'}]}),{'Authorization':'Bearer '+self.key,'X-Test-Pin':owner.lower(),'Content-Type':'application/json'})
   r=c.getresponse();raw=r.read();assert r.status==200,(r.status,raw[:400]);return hashlib.sha256(raw).hexdigest()
  finally:c.close()
 def job(self,ident,phase):
  v=self.call('transfer-status',id=ident)
  if v['phase'] in ('failed','interrupted'):raise AssertionError(v)
  return v if v['phase']==phase else None

def run():
 scope=uuid.uuid4().hex[:12];network='cpa-transfer-test-'+scope;fixture=None;processes=[];states=[];cards=[];report={'real_accounts_used':False,'production_changed':False,'cases':{}}
 images=json.loads((ROOT/'image.json').read_text());specs=json.loads((ROOT/'tls-fixture/accounts.json').read_text())
 root=Path(tempfile.mkdtemp(prefix='cpa-transfer-chain-',dir='/tmp'));root.chmod(0o700)
 try:
  docker('network','create','--internal','--label','cpa.socks-lab='+scope,network)
  fixture=docker('run','-d','--pull=never','--network',network,'--read-only','--cap-drop','ALL','--tmpfs','/tmp:mode=1777','--tmpfs','/mock:mode=1777',images['tls_fixture'])
  ip=json.loads(docker('inspect',fixture))[0]['NetworkSettings']['Networks'][network]['IPAddress']
  definition=root/'fixture.json';definition.write_text(json.dumps({'mode':'closed_tls_test','scope':scope,'network':network,'ip':ip,'accounts':specs}));definition.chmod(0o600)
  for name in ('source','target'):
   state=root/name;state.mkdir(mode=0o700);states.append(state);backup=state/'backups';backup.mkdir(mode=0o700)
   with (state/'launch.log').open('ab') as log:
    env=dict(os.environ)
    if sys.platform=='linux' and name=='target':env.update(CPA_DESKTOP_PUBLIC_ORIGIN=os.environ.get('CPA_TEST_DESKTOP_ORIGIN','https://192.0.2.10:8979'),CPA_DESKTOP_GATEWAY_PORT='8319')
    p=subprocess.Popen(['python3','-B',str(ROOT/('tests/linux_transfer_launch.py' if sys.platform=='linux' else 'launch.py')),'--state',str(state),'--ephemeral','--network-fixture',str(definition),'--backup-directory',str(backup)],stdout=log,stderr=log,env=env)
   processes.append(p);wait(lambda:(state/'launch.json').exists());
  source,target=[Client(s) for s in states]
  for owner in ('A','B'):
   source.call('register',slug=owner.lower(),label='迁移测试 '+owner,provider='claude-subscription')
   source.call('create',slug=owner.lower(),proxy_url='socks5h://test-'+owner+':fixture-password-'+owner+'@'+ip+':'+str(specs[owner]['proxy_port']))
   card=source.card(owner);cards.append(card)
   wait(lambda:source.worker(owner,'/health')[0]==200)
   code,pending=source.worker(owner,'/auth/begin');assert code==200
   p=subprocess.run(CLI+['exec','--user','1001:1001','-i',card['container'],'python3','-B','-c',AUTHORIZE],input=json.dumps({'url':pending['authorization_url']}),text=True,capture_output=True,check=True)
   wait(lambda:source.worker(owner,'/health')[1].get('authorized'))
   source.call('retry-backup',slug=owner.lower())
   source.model(owner)
  before=source.worker('A','/health')[1]['revision'];password='fictional-migration-password'
  export=source.call('transfer-export',slug='a',mode='migration',password=password)
  source.model('B');report['cases']['B_serves_during_A_export']=True
  complete=wait(lambda:source.job(export['id'],'complete'))
  assert docker('inspect','--format','{{.State.Running}}',source.card('A')['container'])=='false'
  raw=bytearray()
  while len(raw)<complete['bytes']:
   part=source.call('transfer-download',id=export['id'],offset=len(raw));raw.extend(base64.b64decode(part['data']))
  assert hashlib.sha256(raw).hexdigest()==complete['sha256'];report['cases']['download_hash_verified']=True
  upload=target.call('transfer-upload',bytes=len(raw))
  for offset in range(0,len(raw),262144):target.call('transfer-upload-chunk',id=upload['id'],offset=offset,data=base64.b64encode(raw[offset:offset+262144]).decode())
  target.call('transfer-inspect',id=upload['id'],password=password);preview=wait(lambda:target.job(upload['id'],'preview'))
  target.call('transfer-restore',id=upload['id'],confirm_runtime_changes=True);wait(lambda:target.job(upload['id'],'imported_stopped'));cards.append(target.card('A'))
  assert docker('inspect','--format','{{.State.Running}}',target.card('A')['container'])=='false'
  assert source.card('A')['environment_id']==target.card('A')['environment_id']
  report['cases']['import_stopped_and_environment_id_preserved']=True
  target.call('transfer-activate',id=upload['id'],other_host_stopped=True);wait(lambda:target.job(upload['id'],'activated'))
  assert target.worker('A','/health')[1]['revision']==before
  target.model('A');source.model('B');report['cases']['imported_A_and_original_B_reply']=True
  report['cases']['credential_revision_preserved_no_reauthorization']=True
  opened=target.call('open-browser',slug='a');assert opened.get('viewer_url')
  browser_url=urlsplit(opened['viewer_url'])
  if browser_url.scheme=='https':
   context=ssl.create_default_context(cafile='/etc/cpa-local-tls/certificate.pem');context.check_hostname=False
   viewer=http.client.HTTPSConnection('127.0.0.1',browser_url.port,timeout=30,context=context)
  else:viewer=http.client.HTTPConnection(browser_url.hostname,browser_url.port,timeout=30)
  viewer.request('GET',browser_url.path,headers={'Host':browser_url.netloc});response=viewer.getresponse();page=response.read();viewer.close()
  assert response.status==200 and b'websockify' in page
  if browser_url.scheme=='https':
   with context.wrap_socket(socket.create_connection(('127.0.0.1',browser_url.port),timeout=15),server_hostname=browser_url.hostname) as ws:
    path=browser_url.path.rsplit('/',1)[0]+'/websockify';origin=browser_url.scheme+'://'+browser_url.netloc
    ws.sendall(('GET '+path+' HTTP/1.1\r\nHost: '+browser_url.netloc+'\r\nOrigin: '+origin+'\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: '+base64.b64encode(os.urandom(16)).decode()+'\r\n\r\n').encode())
    handshake=b''
    while b'\r\n\r\n' not in handshake:
     chunk=ws.recv(4096);assert chunk;handshake+=chunk
    assert b' 101 ' in handshake.split(b'\r\n',1)[0]
   report['cases']['public_origin_desktop_https_websocket']=True
  target.call('close-browser',slug='a');report['cases']['restored_browser_open_close']=True
  # Fail after registration/container creation: only newly imported B resources
  # may be cleaned, while original B and already restored A keep working.
  eb=source.call('transfer-export',slug='b',mode='backup',password=password)
  done=wait(lambda:source.job(eb['id'],'complete'));raw_b=bytearray()
  while len(raw_b)<done['bytes']:
   part=source.call('transfer-download',id=eb['id'],offset=len(raw_b));raw_b.extend(base64.b64decode(part['data']))
  bad=target.call('transfer-upload',bytes=len(raw_b))
  for offset in range(0,len(raw_b),262144):target.call('transfer-upload-chunk',id=bad['id'],offset=offset,data=base64.b64encode(raw_b[offset:offset+262144]).decode())
  target.call('transfer-inspect',id=bad['id'],password=password);wait(lambda:target.job(bad['id'],'preview'))
  blocker=states[1]/'broker-private/credential-floor-B.json';blocker.mkdir()
  target.call('transfer-restore',id=bad['id'],confirm_runtime_changes=True)
  wait(lambda:target.call('transfer-status',id=bad['id'])['phase']=='failed');blocker.rmdir()
  failed_card=target.card('B');cards.append(failed_card)
  target.call('transfer-discard',id=bad['id']);wait(lambda:target.job(bad['id'],'discarded'))
  assert not (states[1]/'broker-private/environments/B.json').exists()
  assert not docker('ps','-aq','--filter','label=cpa.transfer='+bad['id'])
  assert not docker('volume','ls','-q','--filter','label=cpa.transfer='+bad['id'])
  target.model('A');source.model('B');report['cases']['partial_import_cleanup_preserves_A_and_source_B']=True
  if sys.platform=='linux':
   from tests.newapi_transfer_acceptance import verify
   report['cases']['newapi_to_imported_account']=verify(target,root)
  report['archive_bytes']=len(raw);report['runtime_changes']=preview['runtime_changes']
 finally:
  for p in reversed(processes):
   if p.poll() is None:stop(p)
  for state in states:
   for path in (state/'broker-private/environments').glob('*.json'):
    item=json.loads(path.read_text())
    if 'container'in item and item not in cards:cards.append(item)
  for card in cards:
   if card.get('container'):subprocess.run(CLI+['rm','-f',card['container']],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
   for k in ('volume','backup','network_config'):
    if card.get(k):subprocess.run(CLI+['volume','rm',card[k]],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  for state in states:
   for path in (state/'broker-private/transfers').glob('*/job.json'):
    job=json.loads(path.read_text())
    if job.get('staging_volume'):subprocess.run(CLI+['volume','rm',job['staging_volume']],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  if fixture:subprocess.run(CLI+['rm','-f',fixture],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  subprocess.run(CLI+['network','rm',network],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  report['test_state']=str(root);(ROOT/'evidence/account-transfer-chain.json').write_text(json.dumps(report,indent=2))
 print(json.dumps(report,indent=2))

if __name__=='__main__':run()
