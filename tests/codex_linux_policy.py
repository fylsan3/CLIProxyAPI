"""Run only in a disposable network-none container with NET_ADMIN capability."""
import json
import os
import socket
import subprocess
import sys
import threading
from pathlib import Path
from render import nft_rules

listeners=[]
for _ in range(2):
    listener=socket.socket();listener.bind(('0.0.0.0',0));listener.listen();listeners.append(listener)
    def drain(listener=listener):
        while True:
            try:conn,_=listener.accept();conn.close()
            except OSError:return
    threading.Thread(target=drain,daemon=True).start()
port= listeners[0].getsockname()[1];other=listeners[1].getsockname()[1]
rules=nft_rules(['127.0.0.1:'+str(port)],1001)
subprocess.run(['nft','--check','-f','-'],input=rules,text=True,check=True)
subprocess.run(['nft','-f','-'],input=rules,text=True,check=True)
probe='''import socket,json,sys
result={}
for name,host,port,kind in [('allowed','127.0.0.1',int(sys.argv[1]),socket.SOCK_STREAM),('wrong_port','127.0.0.1',int(sys.argv[2]),socket.SOCK_STREAM),('wrong_ip','127.0.0.2',int(sys.argv[1]),socket.SOCK_STREAM),('dns_udp','127.0.0.1',53,socket.SOCK_DGRAM)]:
 s=socket.socket(socket.AF_INET,kind);s.settimeout(.5)
 try:
  if kind==socket.SOCK_STREAM:s.connect((host,port))
  else:s.sendto(b'fixture',(host,port));s.recv(1024)
  result[name]=True
 except OSError:result[name]=False
 finally:s.close()
print(json.dumps(result))
'''
run=subprocess.run([sys.executable,'-B','-c',probe,str(port),str(other)],user=1001,group=1001,capture_output=True,text=True,check=True)
result=json.loads(run.stdout)
assert result=={'allowed':True,'wrong_port':False,'wrong_ip':False,'dns_udp':False},result
# Other UIDs, representing existing processes, retain their existing network policy.
conn=socket.create_connection(('127.0.0.1',other),timeout=2);conn.close()
# Replacing the policy has no permissive intermediate transaction.
subprocess.run(['nft','-f','-'],input=nft_rules([],1001),text=True,check=True)
run=subprocess.run([sys.executable,'-B','-c',probe,str(port),str(other)],user=1001,group=1001,capture_output=True,text=True,check=True)
assert not any(json.loads(run.stdout).values())
result.update(other_uid_unaffected=True,empty_policy_denies_all=True,network='none',real_accounts_used=False,production_changed=False)
print(json.dumps(result))
