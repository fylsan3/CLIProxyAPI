"""Disposable Linux fixture launcher; root is test-only, not production deployment."""
import argparse,json,os,signal,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from saved_config import prepare
from retention import write_json
from portable_backup import configure_destination
from version import release_info
p=argparse.ArgumentParser();p.add_argument('--state',type=Path,required=True);p.add_argument('--network-fixture',type=Path,required=True);p.add_argument('--backup-directory',type=Path,required=True);p.add_argument('--ephemeral',action='store_true');a=p.parse_args()
network=json.loads(a.network_fixture.read_text());assert network['mode']=='closed_tls_test'
release_info();state=a.state;private=state/'broker-private';private.mkdir(mode=0o700,exist_ok=True);(state/'auth-empty').mkdir(mode=0o700,exist_ok=True)
config,keypath,key,port=prepare(ROOT,state);write_json(private/'network-fixture.json',network);write_json(private/'central-view.json',{'port':port,'key':key});configure_destination(private,a.backup_directory)
sock=state/'control.sock';processes=[];stopped=False
def stop(*unused):
 global stopped
 stopped=True
signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
try:
 with (state/'broker.log').open('ab') as log:processes.append(subprocess.Popen([sys.executable,'-B',str(ROOT/'broker.py'),str(private),str(sock)],stdout=log,stderr=log))
 for _ in range(100):
  if sock.exists():break
  if processes[0].poll() is not None:raise RuntimeError('test_broker_failed')
  time.sleep(.1)
 else:raise RuntimeError('test_socket_timeout')
 env=dict(os.environ,CPA_CONTAINER_ROUTING='1',CPA_CONTAINER_SOCKET=str(sock),MANAGEMENT_STATIC_PATH=str(ROOT/'static'))
 script='import sys,os;sys.path.insert(0,sys.argv[1]);from network_guard import enforce;enforce();os.execv(sys.argv[2],sys.argv[2:])'
 with (state/'central.log').open('ab') as log:processes.append(subprocess.Popen([sys.executable,'-B','-c',script,str(ROOT/'linux'),str(ROOT/'central/cli-proxy-api-linux-amd64'),'-config',str(config),'-local-model'],stdout=log,stderr=log,env=env))
 time.sleep(1)
 write_json(state/'launch.json',{'api_base':'http://127.0.0.1:'+str(port),'management_url':'http://127.0.0.1:'+str(port)+'/accounts.html','api_key_file':str(keypath)})
 while not stopped:
  if any(x.poll() is not None for x in processes):raise RuntimeError('test_child_exited')
  time.sleep(.2)
finally:
 for child in reversed(processes):
  if child.poll() is None:
   child.terminate()
   try:child.wait(20)
   except subprocess.TimeoutExpired:child.kill();child.wait()
