"""Disposable no-network containers, fake encrypted archives, no provider calls."""
import hashlib,json,subprocess,sys,time,uuid
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from capture_console_test import CaptureTest,ROOT,SID
from capture_console import execute
from host_runtime import docker_cli
cli=docker_cli();created=[];volumes=[];fixture=CaptureTest();fixture.setUp()
def run(*args):return subprocess.check_output(cli+list(args),stderr=subprocess.PIPE,text=True).strip()
try:
 image=json.loads((ROOT/'image.json').read_text())['id']
 run('image','inspect',image)
 containers={};prefix='cpa-capture-fixture-'+uuid.uuid4().hex[:10]
 for owner in ('A','B'):
  name=prefix+'-'+owner.lower();vol=name+'-data';run('volume','create','--label','cpa.test=capture-console',vol);volumes.append(vol)
  ident=run('run','-d','--name',name,'--label','cpa.test=capture-console','--network','none','--read-only','--cap-drop','ALL','--cap-add','CHOWN','--cap-add','DAC_OVERRIDE','--security-opt','no-new-privileges','--memory','512m','--cpus','1','--tmpfs','/tmp:rw,nosuid,nodev,size=32m','--mount','type=volume,source='+vol+',target=/state','--entrypoint','python3',image,'-B','-c',"import os,time;os.chown('/state',0,0);os.chmod('/state',0o700);os.chown('/state',1001,1001);time.sleep(3600)")
  created.append(ident);containers[owner]=ident
  for _ in range(30):
   try:
    execute(ident,{'op':'list','offset':0});break
   except ValueError:time.sleep(.1)
  else:raise AssertionError('fixture start failed: '+run('logs',ident))
 fixture.broker.inspect=lambda owner:json.loads(run('inspect',containers[owner]))[0]
 fixture.service.runner=execute
 fixture.fixture();run('cp',str(fixture.states['A'])+'/.',containers['A']+':/state/')
 run('exec',containers['A'],'python3','-c',"import os;[(os.chown(os.path.join(p,n),1001,1001)) for p,ds,fs in os.walk('/state') for n in ds+fs]")
 assert fixture.ask('capture-set',enabled=True,request_limit=3)[0]==200
 assert not fixture.ask('capture-list','b',offset=0)[1]['window']['enabled']
 run('restart',containers['A'])
 for _ in range(30):
  code,observed=fixture.ask('capture-list',offset=0)
  if code==200:break
  time.sleep(.1)
 assert code==200,(code,observed)
 assert observed['window']['active']
 code,prepared=fixture.ask('capture-prepare',sample_id=SID);assert code==200,(code,prepared)
 assert fixture.ask('capture-read',sample_id=SID,offset=0,sha256=prepared['sha256'])[0]==200
 prep,raw,value=fixture.original();assert value['source']=='captured_original'
 assert b'TOKEN_SECRET' in raw
 prep,raw,value=fixture.original(kind='body');assert value['source']=='captured_original_bodies'
 assert 'CLIENT_SECRET' in value['request']['text'] and 'REPLY_SECRET' in value['response']['text']
 assert b'TOKEN_SECRET' not in raw and b'COOKIE_SECRET' not in raw
 run('exec','--user','1001:1001',containers['A'],'python3','-B','-c',"import sys;sys.path.insert(0,'/opt/native');import sample_export;assert sample_export.decode_brotli(bytes.fromhex('0b058068656c6c6f20776f726c6403'),limit=4194304)==b'hello world'")
 assert fixture.ask('capture-set',enabled=False,request_limit=3)[0]==200
 assert not fixture.ask('capture-list',offset=0)[1]['window']['active']
 run('exec','--user','1001:1001',containers['A'],'python3','-c',"import shutil;from pathlib import Path;p=Path('/state/http-samples')/('a'*24);shutil.copytree(p/'0001',p/'0002')")
 code,result=fixture.ask('capture-prune',confirm=True,keep_latest=1);assert code==200,(code,result)
 assert result['deleted']==1 and result['kept_sample_id']=='a'*24+'-0002'
 assert len(fixture.ask('capture-list',offset=0)[1]['samples'])==1
 assert fixture.ask('capture-set','b',enabled=True,request_limit=3)[0]==200
 run('stop',containers['A'])
 assert fixture.ask('capture-set',enabled=False,request_limit=3)[0]==409
 assert fixture.ask('capture-list','b',offset=0)[1]['window']['active']
 assert fixture.ask('capture-set','b',enabled=False,request_limit=3)[0]==200
 print(json.dumps({'passed':True,'cases':['actual-docker-exec','prune-keeps-one-in-account-volume','A-B-window-isolation','A-restart-preserves-window','existing-image-sanitizer-export','A-stopped-B-usable','explicit-stop'],'health_capability':'mocked; worker admission covered separately','real_accounts':False,'provider_calls':0,'network':'none'}))
finally:
 for ident in created:
  subprocess.run(cli+['rm','-f',ident],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 for vol in volumes:
  subprocess.run(cli+['volume','rm',vol],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 fixture.tearDown()
