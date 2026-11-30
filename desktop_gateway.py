"""Loopback gateway for existing capability-protected desktop sessions.

Only live Relay instances are reachable; clients cannot choose a destination port.
The reverse proxy supplies TLS. No new authorization or browser session is created.
"""
import re,select,socket,socketserver,threading
from urllib.parse import urlsplit

class DesktopGateway(socketserver.ThreadingTCPServer):
    daemon_threads=True
    allow_reuse_address=True
    def __init__(self,origin,port,relays,lock):
        value=urlsplit(origin)
        if value.scheme!='https' or not value.hostname or value.path not in ('','/') or value.query or value.fragment or value.username:
            raise ValueError('desktop_public_origin_invalid')
        self.origin='https://'+value.netloc
        self.authority=value.netloc
        self.relays,self.lock=relays,lock
        super().__init__(('127.0.0.1',port),Handler)
        threading.Thread(target=self.serve_forever,kwargs={'poll_interval':.1},daemon=True).start()
    def url(self,relay):return self.origin+'/desktop/'+relay.token+'/desktop.html'
    def close(self):self.shutdown();self.server_close()

class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        try:self.forward()
        except (OSError,ValueError,UnicodeError):pass
    def deny(self):
        self.request.sendall(b'HTTP/1.1 404 Not Found\r\nConnection: close\r\nContent-Length: 0\r\n\r\n')
    def forward(self):
        client=self.request;client.settimeout(10);buf=b''
        while b'\r\n\r\n' not in buf and len(buf)<16384:
            block=client.recv(4096)
            if not block:return
            buf+=block
        head,sep,body=buf.partition(b'\r\n\r\n')
        if not sep:return self.deny()
        lines=head.decode('latin1').split('\r\n');method,path,version=lines[0].split(' ')
        match=re.fullmatch(r'/desktop/([A-Za-z0-9_-]{40})/([A-Za-z0-9_./-]+)',path)
        if not match or '..' in match[2].split('/') or method not in ('GET','POST'):return self.deny()
        headers={}
        for line in lines[1:]:
            name,value=line.split(':',1);name=name.lower();value=value.strip()
            if name in headers:return self.deny()
            headers[name]=value
        if headers.get('host')!=self.server.authority or headers.get('origin',self.server.origin)!=self.server.origin:return self.deny()
        if method=='POST' and (match[2]!='restore-browser' or headers.get('origin')!=self.server.origin):return self.deny()
        if headers.get('upgrade','').lower()=='websocket' and headers.get('origin')!=self.server.origin:return self.deny()
        with self.server.lock:
            relay=next((r for r in self.server.relays.values() if r.token==match[1] and not r.closed.is_set()),None)
        if relay is None:return self.deny()
        # Relay still enforces its existing token, path, method, origin and
        # live-container checks. Only the trusted public origin is translated.
        headers['host']=relay.authority
        if 'origin' in headers:headers['origin']='http://'+relay.authority
        outgoing=method+' /'+match[1]+'/'+match[2]+' '+version+'\r\n'
        outgoing+='\r\n'.join(k+': '+v for k,v in headers.items())+'\r\n\r\n'
        with socket.create_connection(relay.server_address,timeout=10) as target:
            target.sendall(outgoing.encode('latin1')+body)
            while not relay.closed.is_set():
                ready,_,_=select.select([client,target],[],[],1)
                for source in ready:
                    chunk=source.recv(65536)
                    if not chunk:return
                    (target if source is client else client).sendall(chunk)
