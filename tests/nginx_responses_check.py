"""Standalone loopback nginx acceptance. No production config or provider calls."""
import base64, hashlib, http.client, http.server, json, os, socket, subprocess, tempfile, threading, time
from pathlib import Path

def port():
    with socket.socket() as s:s.bind(('127.0.0.1',0));return s.getsockname()[1]
observed=[]
class Upstream(http.server.BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(self,*args):pass
    def do_POST(self):
        b=self.rfile.read(int(self.headers.get('Content-Length',0)))
        observed.append({'kind':'http','upgrade':self.headers.get('Upgrade'),'connection':self.headers.get('Connection')})
        self.send_response(200);self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
    def do_GET(self):
        assert self.headers.get('Upgrade','').lower()=='websocket'
        assert self.headers.get('Connection','').lower()=='upgrade'
        observed.append({'kind':'ws','upgrade':self.headers.get('Upgrade'),'connection':self.headers.get('Connection')})
        key=self.headers['Sec-WebSocket-Key'];value=base64.b64encode(hashlib.sha1((key+'258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode()
        self.send_response(101);self.send_header('Upgrade','websocket');self.send_header('Connection','Upgrade');self.send_header('Sec-WebSocket-Accept',value);self.end_headers()
        self.wfile.write(b'\x81\x02OK');self.wfile.flush();self.close_connection=True

upstream=http.server.ThreadingHTTPServer(('127.0.0.1',0),Upstream);threading.Thread(target=upstream.serve_forever,daemon=True).start()
front=port();p=None
try:
    with tempfile.TemporaryDirectory(prefix='cpa-nginx-codex-') as d:
        root=Path(d);root.chmod(0o755)
        config=f'''pid {root}/nginx.pid;
error_log {root}/error.log;
events {{worker_connections 32;}}
http {{
  access_log off;
  map $http_upgrade $cpa_responses_connection {{default upgrade; '' '';}}
  server {{listen 127.0.0.1:{front};
    location = /v1/responses {{
      proxy_pass http://127.0.0.1:{upstream.server_port};
      proxy_http_version 1.1;
      proxy_set_header Upgrade $http_upgrade;
      proxy_set_header Connection $cpa_responses_connection;
      proxy_buffering off;
      proxy_read_timeout 3900s;
      proxy_send_timeout 3900s;
    }}
  }}
}}
'''
        path=root/'nginx.conf';path.write_text(config)
        subprocess.run(['nginx','-t','-p',d,'-c',str(path)],check=True,capture_output=True)
        p=subprocess.Popen(['nginx','-p',d,'-c',str(path),'-g','daemon off;'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        for _ in range(50):
            try:
                with socket.create_connection(('127.0.0.1',front),timeout=.5):break
            except OSError:time.sleep(.1)
        c=http.client.HTTPConnection('127.0.0.1',front,timeout=5);c.request('POST','/v1/responses',b'{"fixture":"OK"}',{'Content-Type':'application/json'});r=c.getresponse();assert r.status==200 and r.read()==b'{"fixture":"OK"}';c.close()
        with socket.create_connection(('127.0.0.1',front),timeout=5) as s:
            key=base64.b64encode(os.urandom(16)).decode()
            s.sendall(('GET /v1/responses HTTP/1.1\r\nHost: localhost\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: '+key+'\r\n\r\n').encode())
            f=s.makefile('rb');assert b'101' in f.readline()
            while f.readline()!=b'\r\n':pass
            assert f.read(4)==b'\x81\x02OK';f.close()
        assert observed[0]['upgrade'] is None and observed[1]['kind']=='ws'
        p.terminate();p.wait(timeout=10);p=None
        print(json.dumps({'nginx_syntax':True,'http_body_preserved':True,'websocket_upgrade_and_frame':True,'observed':observed,'production_changed':False,'real_accounts_used':False}))
finally:
    if p is not None:p.terminate();p.wait(timeout=10)
    upstream.shutdown();upstream.server_close()
