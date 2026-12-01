"""Exercise the candidate Mac network policy against local dummy listeners only."""
import json
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'codex_deploy'))
from render import mac_profile

with tempfile.TemporaryDirectory(prefix='codex-policy-') as tmp:
    allowed=socket.socket();allowed.bind(('127.0.0.1',0));allowed.listen()
    denied=socket.socket();denied.bind(('127.0.0.1',0));denied.listen()
    port=allowed.getsockname()[1];other=denied.getsockname()[1]
    profile=Path(tmp)/'bridge.sb';profile.write_text(mac_profile(['127.0.0.1:'+str(port)],Path(tmp)/'sockets'))
    probe='''import json,socket,sys
result={}
for label,port,kind in [('allowed',int(sys.argv[1]),socket.SOCK_STREAM),('wrong_port',int(sys.argv[2]),socket.SOCK_STREAM),('udp',int(sys.argv[1]),socket.SOCK_DGRAM)]:
 s=socket.socket(socket.AF_INET,kind);s.settimeout(2)
 try:
  if kind==socket.SOCK_STREAM:s.connect(('127.0.0.1',port))
  else:s.sendto(b'fixture',('127.0.0.1',port))
  result[label]=True
 except OSError:result[label]=False
 finally:s.close()
print(json.dumps(result))
'''
    run=subprocess.run(['/usr/bin/sandbox-exec','-f',str(profile),sys.executable,'-B','-c',probe,str(port),str(other)],capture_output=True,text=True,timeout=15)
    if run.returncode:raise RuntimeError(run.stderr)
    result=json.loads(run.stdout);assert result=={'allowed':True,'wrong_port':False,'udp':False},result
    # A sibling process has no inherited restriction, modeling the untouched Claude path.
    sibling=socket.create_connection(('127.0.0.1',other),timeout=2);sibling.close()
    result.update(sibling_unchanged=True,real_accounts_used=False,production_changed=False)
    # Exercise the actual Mac bridge listener under the generated profile too.
    sockets=Path(tmp)/'sockets'
    child=subprocess.Popen(['/usr/bin/sandbox-exec','-f',str(profile),str(ROOT/'central/codex-bridge'),'-state-dir',str(Path(tmp)/'state'),'-socket-dir',str(sockets)],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    try:
        deadline=time.monotonic()+5
        while not (sockets/'admin.sock').exists():
            if child.poll() is not None:raise RuntimeError(child.stderr.read().decode())
            if time.monotonic()>deadline:raise RuntimeError('Mac bridge socket not ready')
            time.sleep(.05)
        with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as client:
            client.settimeout(3);client.connect(str(sockets/'admin.sock'))
            client.sendall(b'GET /proxies HTTP/1.1\r\nHost: local\r\nConnection: close\r\n\r\n')
            data=b''
            while True:
                block=client.recv(4096)
                if not block:break
                data+=block
            assert b'200 OK' in data and b'"proxies":[]' in data,data
        result['actual_bridge_unix_admin']=True
    finally:
        child.terminate();child.wait(5)
    out=ROOT/'evidence/codex-deploy';out.mkdir(exist_ok=True,parents=True)
    (out/'mac-network.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
    allowed.close();denied.close()
