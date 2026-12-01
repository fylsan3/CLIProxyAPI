import json,os,time,subprocess,threading,platform
from pathlib import Path
OUT=Path('/lab/out');OUT.mkdir(exist_ok=True);OUT.chmod(0o777)
processes=[];files=[];results={}
def unprivileged():
 if os.getuid()==0:os.setgid(1001);os.setuid(1001)
def start(name,args,guard=None):
 f=(OUT/(name+'.log')).open('w');files.append(f)
 cmd=(['python3','-B','/lab/'+guard,'--'] if guard else [])+['/lab/lab-arm64']+args
 p=subprocess.Popen(cmd,stdout=f,stderr=subprocess.STDOUT,preexec_fn=unprivileged);processes.append(p);return p
def wait_ready(name,p):
 for _ in range(100):
  if 'ready' in (OUT/(name+'.log')).read_text():return
  if p.poll() is not None:raise RuntimeError((OUT/(name+'.log')).read_text())
  time.sleep(.05)
 raise RuntimeError('startup_timeout '+name)
def stats(p):
 try:
  s=dict((line.split(':',1)[0],line.split(':',1)[1].strip()) for line in Path('/proc/'+str(p.pid)+'/status').read_text().splitlines() if ':' in line)
  ticks=Path('/proc/'+str(p.pid)+'/stat').read_text().split()
  return {'rss_kib':int(s['VmRSS'].split()[0]),'peak_kib':int(s['VmHWM'].split()[0]),'cpu_seconds':(int(ticks[13])+int(ticks[14]))/os.sysconf('SC_CLK_TCK'),'fds':len(list(Path('/proc/'+str(p.pid)+'/fd').iterdir())),'socket_fds':sum(os.readlink(f).startswith('socket:') for f in Path('/proc/'+str(p.pid)+'/fd').iterdir())}
 except (FileNotFoundError,ProcessLookupError):return {}
def run(name,account,scenario,mode='bridge',guard='network_guard.py'):
 p=start(name,['client',mode,account,scenario],guard);p.wait(timeout=30)
 raw=(OUT/(name+'.log')).read_text();values=[]
 for line in raw.splitlines():
  try:values.append(json.loads(line))
  except ValueError:pass
 results[name]={'exit':p.returncode,'values':values};return values
def load(name,n,mode='bridge',guard='network_guard.py'):
 before=stats(br);p=start(name,['client',mode,'A',str(n)],guard);samples=[]
 while p.poll() is None:samples.append({'bridge':stats(br),'client':stats(p)});time.sleep(.05)
 after=stats(br);results[name]={'exit':p.returncode,'result':(OUT/(name+'.log')).read_text(),'bridge_peak_rss_kib':max(s['bridge'].get('rss_kib',0) for s in samples),'client_peak_rss_kib':max(s['client'].get('rss_kib',0) for s in samples),'bridge_cpu_seconds':after['cpu_seconds']-before['cpu_seconds'],'bridge_peak_fds':max(s['bridge'].get('fds',0) for s in samples)}
try:
 fx=start('fixture',['fixture']);wait_ready('fixture',fx)
 a=start('socks-A',['socks','19081','A']);wait_ready('socks-A',a)
 b=start('socks-B',['socks','19082','B']);wait_ready('socks-B',b)
 br=start('bridge',['bridge'],'bridge_guard.py');wait_ready('bridge',br)
 results['environment']={'platform':platform.platform(),'network':'none','accounts':'synthetic only','central_guard':'production copy','bridge_guard':'Landlock allows proxy ports 19081/19082 only; UDP/raw denied'}
 before=stats(br);before_idle_sockets=before['socket_fds'];time.sleep(5);after=stats(br);results['idle']={'before':before,'after':after,'seconds':5,'cpu_delta':after['cpu_seconds']-before['cpu_seconds']}
 run('central-blocks-direct','A','probe')
 run('bridge-blocks-direct','A','probe',guard='bridge_guard.py')
 run('A-basic','A','basic');run('B-basic','B','basic')
 run('websocket','A','ws');run('destination-denied','A','denied');run('wrong-proxy-auth','bad-auth','once')
 load('direct-10',10,'direct',None);load('bridge-10',10);load('direct-100',100,'direct',None);load('bridge-100',100)
 time.sleep(5);results['post_load']=stats(br)
 # Stop A while an encrypted request is in flight; B must remain usable.
 active=start('A-interrupted',['client','bridge','A','10'],'network_guard.py');time.sleep(.5);a.terminate();a.wait();active.wait(timeout=20)
 results['A-interrupted']={'exit':active.returncode,'result':(OUT/'A-interrupted.log').read_text()}
 before=(OUT/'fixture.log').read_text().count('"request"')
 run('A-offline','A','once');after=(OUT/'fixture.log').read_text().count('"request"');results['A-offline']['extra_upstream_requests']=after-before
 run('B-while-A-offline','B','once')
 a=start('socks-A-restarted',['socks','19081','A']);wait_ready('socks-A-restarted',a);run('A-recovered','A','once')
 br.terminate();br.wait();run('bridge-offline','B','once')
 for name in ['socks-A','socks-B','socks-A-restarted']:
  rows=[json.loads(l) for l in (OUT/(name+'.log')).read_text().splitlines() if l.startswith('{')]
  rows=[r for r in rows if 'proxy' in r];results[name+'-observations']={'connections':len(rows),'users':sorted(set(r['user'] for r in rows)),'hosts':sorted(set(r['host'] for r in rows)),'atyp':sorted(set(r['atyp'] for r in rows))}
 checks={}
 for name in ['A-basic','B-basic','B-while-A-offline','A-recovered']:
  checks[name]=bool(results[name]['values']) and all(v['ok'] for v in results[name]['values'])
 for name in ['wrong-proxy-auth','A-offline','bridge-offline']:
  checks[name]=bool(results[name]['values']) and all(not v['ok'] for v in results[name]['values'])
 for name in ['central-blocks-direct','bridge-blocks-direct']:
  checks[name]=all('permission denied' in v for v in results[name]['values'][0].values())
 checks['ws']=results['websocket']['values']==[{'echo':'OK','upgrade':True}]
 checks['deny-target']=results['destination-denied']['values']==[{'blocked':True}]
 checks['no-fallback']=results['A-offline']['extra_upstream_requests']==0
 checks['proxy-identity']=results['socks-A-observations']['users']==['A'] and results['socks-B-observations']['users']==['B']
 checks['remote-dns']=all(results[n+'-observations']['atyp']==[3] for n in ['socks-A','socks-B'])
 for name in ['direct-10','direct-100','bridge-10','bridge-100']:checks[name]=json.loads(results[name]['result'])['failed']==0
 checks['post-load-sockets-released']=results['post_load']['socket_fds']<=before_idle_sockets
 checks['inflight-interrupted']=json.loads(results['A-interrupted']['result'])['failed']==10
 results['checks']=checks;results['passed']=all(checks.values())
 (OUT/'results.json').write_text(json.dumps(results,indent=2));print(json.dumps(results,indent=2))
 if not results['passed']:raise RuntimeError('acceptance failed')
finally:
 for p in processes:
  if p.poll() is None:p.terminate()
 for p in processes:
  try:p.wait(timeout=3)
  except subprocess.TimeoutExpired:p.kill();p.wait()
 for f in files:f.close()
