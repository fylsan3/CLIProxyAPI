"""Disposable native ARM64 lab: no production volumes, accounts or published ports."""
import argparse, datetime, hashlib, json, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from host_runtime import docker_cli
D=docker_cli()

SAMPLE=r'''
import json,os,time
from pathlib import Path
r=Path('/lab/run');result={'time':time.time(),'processes':{}}
pids=json.loads((r/'pids.json').read_text())
for entry in Path('/proc').iterdir():
 if not entry.name.isdigit():continue
 try:
  cmd=(entry/'cmdline').read_bytes().split(b'\0')
  if cmd[:2]==[b'/opt/native/worker',b'call']:pids['claude-call-'+entry.name]=int(entry.name)
  if cmd and cmd[0]==b'/usr/bin/docker':pids['broker-docker-'+entry.name]=int(entry.name)
 except OSError:pass
for name,pid in pids.items():
 try:
  p=Path('/proc')/str(pid);status={}
  for line in (p/'status').read_text().splitlines():
   k,_,v=line.partition(':')
   if k in ('VmRSS','VmHWM','VmSize','Threads'):status[k]=int(v.split()[0])
  parts=(p/'stat').read_text().rsplit(')',1)[1].split();status['cpu_seconds']=(int(parts[11])+int(parts[12]))/os.sysconf('SC_CLK_TCK')
  try:status['io']={k:int(v) for k,v in (x.split(':') for x in (p/'io').read_text().splitlines())}
  except OSError:pass
  result['processes'][name]=status
 except OSError:result['processes'][name]={'exited':True}
c=Path('/sys/fs/cgroup');result['cgroup']={}
for name in ['memory.current','memory.peak','memory.events','cpu.stat','memory.stat','pids.current','memory.max','cpu.max']:
 try:result['cgroup'][name]=(c/name).read_text().strip()
 except OSError:pass
for name in ['phase','results','done']:
 try:result[name]=json.loads((r/(name+'.json')).read_text())
 except OSError:pass
print(json.dumps(result))
'''

def docker(*args,check=True,timeout=60):
 p=subprocess.run(D+list(args),capture_output=True,text=True,check=check,timeout=timeout)
 return (p.stdout+p.stderr if args[0]=='logs' else p.stdout).strip()

def main():
 p=argparse.ArgumentParser();p.add_argument('--seconds',type=int,default=3605);p.add_argument('--baseline',type=int,default=30);p.add_argument('--cooldown',type=int,default=120);p.add_argument('--codex-silent-only',action='store_true');p.add_argument('--central');a=p.parse_args()
 tag='cpa-long-'+str(int(time.time()));out=ROOT/'evidence'/tag;out.mkdir(parents=True)
 staging=Path(tempfile.mkdtemp(prefix=tag+'-'));lab=staging/'lab';lab.mkdir();app=lab/'app';app.mkdir()
 for f in ROOT.glob('*.py'):shutil.copy2(f,app/f.name)
 shutil.copytree(ROOT/'linux',app/'linux',ignore=shutil.ignore_patterns('__pycache__'))
 for name in ['models.json','header-policy.json','VERSION','version.json','release.json']:
  if (ROOT/name).is_file():shutil.copy2(ROOT/name,app/name)
 for src,dst in [('tests/long_task_lab.py','main.py'),('tests/codex_ws_fixture.py','codex_ws_fixture.py'),('central/cli-proxy-api-linux-arm64','central'),('central/codex-bridge-linux-arm64','bridge')]:shutil.copy2(Path(a.central) if dst=='central' and a.central else ROOT/src,lab/dst)
 if not a.codex_silent_only:shutil.copy2('/private/tmp/cpa-long-task-stage/worker',staging/'worker')
 hosts=['api.anthropic.com','platform.claude.com','api.ipify.org','ipwho.is','www.cloudflare.com','auth.openai.com','chatgpt.com','api.openai.com']
 subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-keyout',str(lab/'fixture.key'),'-out',str(lab/'fixture.crt'),'-days','2','-subj','/CN=offline-long-fixture','-addext','subjectAltName='+','.join('DNS:'+h for h in hosts)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True)
 for f in lab.rglob('*'):
  if f.is_dir():f.chmod(0o755)
  else:f.chmod(0o755 if f.name in ['central','bridge'] else 0o644)
 meta={'tag':tag,'case_selection':'codex-ws-silent-only' if a.codex_silent_only else 'all','duration_seconds':a.seconds,'baseline_seconds':a.baseline,'cooldown_seconds':a.cooldown,'platform':'linux/arm64','network':'none','production_changed':False,'real_accounts_used':False,'started_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'containers':{},'binaries':{n:hashlib.sha256(path.read_bytes()).hexdigest() for n,path in [('central',lab/'central'),('bridge',lab/'bridge'),('worker',staging/'worker')] if path.exists()}}
 created=[];ids={}
 def save(): (out/'manifest.json').write_text(json.dumps(meta,indent=2))
 def sample():
  values={}
  for role,ident in ids.items():
   try:values[role]=json.loads(docker('exec',ident,'python3','-B','-c',SAMPLE,timeout=20))
   except Exception as e:values[role]={'error':type(e).__name__}
  with (out/'resources.jsonl').open('a') as f:f.write(json.dumps(values)+'\n')
  return values
 try:
  for role in (['central'] if a.codex_silent_only else ['claude','central']):
   args=['create','--name',tag+'-'+role,'--label','cpa.fixture=one-hour','--network','none','--memory','1g','--memory-swap','1g','--cpus','2','--pids-limit','256','--cap-drop','ALL','--cap-add','FOWNER','--cap-add','CHOWN','--cap-add','SETUID','--cap-add','SETGID','--cap-add','DAC_OVERRIDE','--security-opt','no-new-privileges','-e','CPA_LONG_TASK_FIXTURE=fictional-only','-e','ROLE='+role,'-e','TASK_SECONDS='+str(a.seconds),'-e','COOLDOWN_SECONDS='+str(a.cooldown),'-e','PYTHONDONTWRITEBYTECODE=1']
   if role=='central' and not a.codex_silent_only:
    args+=['--mount','type=bind,src=/usr/bin/docker,dst=/usr/bin/docker,readonly','--mount','type=bind,src=/var/run/docker.sock,dst=/var/run/docker.sock','-e','CLAUDE_CONTAINER='+ids['claude'],'-e','CLAUDE_HOSTNAME='+json.loads(docker('inspect',ids['claude']))[0]['Config']['Hostname']]
   elif role=='claude':
    for v in ['FIXTURE_OWNER=A','CPA_PROVIDER=claude-subscription','PROXY_CONFIG_SHA256=fictional-loopback-only','ENVIRONMENT_ID=fictional-long-environment']:args+=['-e',v]
   if a.codex_silent_only:args+=['-e','CODEX_SILENT_ONLY=1']
   args+=['--entrypoint','python3','cpa-management-candidate:runtime-base','-B','/lab/main.py']
   ident=docker(*args);created.append(ident);ids[role]=ident;meta['containers'][role]=ident;save()
   docker('cp',str(lab),ident+':/lab')
   if role=='claude':
    # Copy into an existing image directory; entrypoint never uses production data.
    docker('cp',str(staging/'worker'),ident+':/opt/native/worker')
   docker('start',ident)
   until=time.monotonic()+100
   while time.monotonic()<until:
    if docker('exec',ident,'cat','/lab/run/ready.json',check=False):break
    info=json.loads(docker('inspect',ident))[0]
    if not info['State']['Running']:raise RuntimeError(role+' fixture exited: '+docker('logs',ident)[-3000:])
    time.sleep(1)
   else:raise RuntimeError(role+' fixture did not become ready: '+docker('logs',ident)[-3000:])
   print(role+' ready',flush=True)
  deadline=time.monotonic()+a.baseline
  while time.monotonic()<deadline:sample();time.sleep(min(10,max(0,deadline-time.monotonic())))
  docker('exec',ids['central'],'touch','/lab/run/start-tasks');meta['tasks_started_at']=datetime.datetime.now(datetime.timezone.utc).isoformat();save()
  print('TASKS_STARTED '+meta['tasks_started_at']+' evidence='+str(out),flush=True)
  deadline=time.monotonic()+a.seconds+260+a.cooldown;last=None
  while time.monotonic()<deadline:
   values=sample();central=values.get('central',{});states={k:v['state'] for k,v in central.get('results',{}).items()}
   if states!=last:print(json.dumps({'states':states,'phase':central.get('phase')}),flush=True);last=states
   if central.get('done'):meta['done']=central['done'];break
   time.sleep(10)
  else:meta['timeout']=True
 finally:
  meta['finished_at']=datetime.datetime.now(datetime.timezone.utc).isoformat()
  for role,ident in ids.items():
   folder=out/role;folder.mkdir(exist_ok=True)
   docker('cp',ident+':/lab/run/.',str(folder),check=False)
   (folder/'container.log').write_text(docker('logs',ident,check=False))
   info=json.loads(docker('inspect','--size',ident))[0];meta.setdefault('container_final',{})[role]={**info['State'],'SizeRw':info.get('SizeRw'),'SizeRootFs':info.get('SizeRootFs')}
  save()
  for ident in reversed(created):docker('rm','-f',ident,check=False)
  shutil.rmtree(staging)
  print('FINISHED '+str(out),flush=True)
 result=json.loads((out/'central/results.json').read_text())
 if meta.get('timeout') or not meta.get('done',{}).get('complete') or not result or any(v.get('state')!='passed' for v in result.values()):
  raise RuntimeError('long-task acceptance failed; see '+str(out))

if __name__=='__main__':main()
