"""Run inside a network-none Ubuntu fixture container, using fictional accounts.
The real central binary is launched under the unchanged Linux network guard.
"""
import base64, datetime, http.server, json, os, pathlib, signal, socket, socketserver
import ssl, struct, subprocess, threading, time, urllib.request, urllib.error

ROOT=pathlib.Path('/lab')
RUN=ROOT/'run'; RUN.mkdir(exist_ok=True)
controller_requests=[];claude_stream_started=threading.Event();claude_stream_release=threading.Event()
requests=[]; tunnels=[]; children=[]; logs=[]; checks=[]
key='fictional-management-key-only'
hold_release=threading.Event();hold_started=[]
from codex_ws_fixture import accept as accept_ws, receive as receive_ws, send_frame
ws_events=[];ws_closed=[]

def memory(pid):
    values={}
    for line in pathlib.Path('/proc/'+str(pid)+'/status').read_text().splitlines():
        if line.startswith(('VmRSS:', 'VmHWM:')):
            k,v=line.split(':',1);values[k+'_KiB']=int(v.split()[0])
    return values

def jwt():
    value={'email':'codex-fixture@example.invalid','https://api.openai.com/auth':{'chatgpt_account_id':'fixture-account','chatgpt_plan_type':'plus'}}
    enc=lambda x:base64.urlsafe_b64encode(json.dumps(x).encode()).decode().rstrip('=')
    return enc({'alg':'none','typ':'JWT'})+'.'+enc(value)+'.'

class Upstream(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_GET(self):
        if self.headers.get('Upgrade','').lower()!='websocket':self.send_error(404);return
        accept_ws(self)
        requests.append({'path':self.path,'headers':dict(self.headers),'transport':'websocket'})
        try:
            while True:
                opcode,raw=receive_ws(self.rfile)
                if opcode==8:break
                if opcode==9:send_frame(self.connection,raw,opcode=10);continue
                event=json.loads(raw);ws_events.append(event)
                if b'fixture cancel' in raw:continue
                rid='resp_ws_'+str(len(ws_events))
                response={'id':rid,'object':'response','status':'completed','model':'gpt-6-sol','output':[{'type':'message','role':'assistant','content':[{'type':'output_text','text':'WS_FIXTURE_OK'}]}],'usage':{'input_tokens':1,'output_tokens':1,'total_tokens':2}}
                send_frame(self.connection,{'type':'response.created','response':{'id':rid,'object':'response','status':'in_progress','output':[]}})
                send_frame(self.connection,{'type':'response.output_text.delta','delta':'WS_FIXTURE_OK','response_id':rid,'output_index':0,'content_index':0})
                send_frame(self.connection,{'type':'response.completed','response':response})
        except (OSError,EOFError):pass
        finally:ws_closed.append(1);self.close_connection=True
    def do_POST(self):
        body=self.rfile.read(int(self.headers.get('Content-Length',0)))
        if b'fixture hold' in body:
            hold_started.append(1);hold_release.wait(15)
        requests.append({'path':self.path,'headers':dict(self.headers),'body_length':len(body),'claude_marker_seen':b'claude-isolation-' in body})
        if self.path=='/oauth/token':
            data={'access_token':'fixture-access','refresh_token':'fixture-refresh','id_token':jwt(),'expires_in':86400,'token_type':'Bearer'}
            payload=json.dumps(data).encode();kind='application/json'
        else:
            data={'type':'response.completed','response':{'id':'resp_fixture','object':'response','status':'completed','model':'gpt-5.4','output':[{'type':'message','role':'assistant','content':[{'type':'output_text','text':('X'*(2<<20) if b'fixture large' in body else 'CODEX_FIXTURE_OK')}]}],'usage':{'input_tokens':1,'output_tokens':1,'total_tokens':2}}}
            payload=('event: response.completed\ndata: '+json.dumps(data)+'\n\n').encode();kind='text/event-stream'
        self.send_response(200);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(payload)));self.end_headers();self.wfile.write(payload)

def read(sock,n):
    out=b''
    while len(out)<n:
        part=sock.recv(n-len(out))
        if not part: raise EOFError()
        out+=part
    return out

class Socks(socketserver.BaseRequestHandler):
    def handle(self):
        c=self.request;up=None
        try:
            c.settimeout(5);v,n=read(c,2);methods=read(c,n)
            assert v==5 and 2 in methods;c.sendall(b'\x05\x02')
            v,n=read(c,2);user=read(c,n);password=read(c,read(c,1)[0]);assert user==b'fixture' and password==b'fixture'
            c.sendall(b'\x01\x00');v,cmd,_,atyp=read(c,4);assert cmd==1 and atyp==3
            host=read(c,read(c,1)[0]).decode();port=struct.unpack('!H',read(c,2))[0]
            assert host in ('auth.openai.com','chatgpt.com','api.openai.com') and port==443
            tunnels.append({'host':host,'port':port,'atyp':atyp,'proxy':'a'})
            up=socket.create_connection(upstream.server_address);c.sendall(b'\x05\x00\x00\x01\x7f\x00\x00\x01\x00\x00');c.settimeout(None);up.settimeout(None)
            def copy(a,b):
                try:
                    while True:
                        data=a.recv(65536)
                        if not data:break
                        b.sendall(data)
                except OSError:pass
                finally:
                    for item in (a,b):
                        try:item.shutdown(socket.SHUT_RDWR)
                        except OSError:pass
            worker=threading.Thread(target=copy,args=(up,c),daemon=True);worker.start();copy(c,up);worker.join(2)
        except (OSError,EOFError,AssertionError):pass
        finally:
            if up:up.close()

class TCP(socketserver.ThreadingTCPServer): allow_reuse_address=True;daemon_threads=True
class Unix(socketserver.ThreadingMixIn,socketserver.UnixStreamServer): daemon_threads=True
class Controller(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_POST(self):
        incoming=self.rfile.read(int(self.headers.get('Content-Length',0)))
        controller_requests.append({'path':self.path,'claude_marker_seen':b'claude-isolation-' in incoming})
        if self.path=='/admin/list':
            future='2030-01-01T00:00:00Z'
            data={'projects':[{'slug':'fixture-claude','identity':{'email':'claude@example.invalid'},'models':['test-project-shared'],'ready':True,'routing':{'disabled':False,'weight':1,'priority':0},'state':{'authorized':True,'refresh_due':False,'expires':future}}]}
        elif self.path=='/v1/messages':
            if b'claude-isolation-stream' in incoming:
                self.send_response(200);self.send_header('Content-Type','text/event-stream');self.send_header('Connection','close');self.end_headers()
                def event(kind,**fields):
                    self.wfile.write(('event: '+kind+'\ndata: '+json.dumps(dict(type=kind,**fields))+'\n\n').encode());self.wfile.flush()
                event('message_start',message={'id':'msg_isolation','type':'message','role':'assistant','model':'test-project-shared','content':[],'usage':{'input_tokens':1,'output_tokens':0}})
                event('content_block_start',index=0,content_block={'type':'text','text':''})
                event('content_block_delta',index=0,delta={'type':'text_delta','text':'CLAUDE_'})
                claude_stream_started.set()
                if not claude_stream_release.wait(20):raise AssertionError('fixture stream not released')
                event('content_block_delta',index=0,delta={'type':'text_delta','text':'ISOLATION_OK'})
                event('content_block_stop',index=0)
                event('message_delta',delta={'stop_reason':'end_turn','stop_sequence':None},usage={'output_tokens':2})
                event('message_stop');self.close_connection=True;return
            data={'id':'msg_fixture','type':'message','role':'assistant','model':'test-project-shared','content':[{'type':'text','text':'CLAUDE_FIXTURE_OK'}],'stop_reason':'end_turn','usage':{'input_tokens':1,'output_tokens':1}}
        else:
            self.send_error(400);return
        body=json.dumps(data).encode();self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)

def spawn(name,args,env=None):
    f=(RUN/(name+'.log')).open('wb');logs.append(f)
    p=subprocess.Popen(args,cwd=RUN,env={**os.environ,**(env or {})},stdout=f,stderr=f);children.append(p);return p

def call(path,body=None,method=None):
    request=urllib.request.Request(base+path,data=None if body is None else json.dumps(body).encode(),method=method,headers={'Content-Type':'application/json','Authorization':'Bearer '+key})
    try:
        with urllib.request.urlopen(request,timeout=20) as response:return response.status,response.read()
    except urllib.error.HTTPError as error:return error.code,error.read()

def wait(check,timeout=15):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        try:
            result=check()
            if result:return result
        except OSError:pass
        time.sleep(.1)
    raise AssertionError('condition timed out')

try:
    upstream=http.server.ThreadingHTTPServer(('127.0.0.1',0),Upstream)
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);context.load_cert_chain(ROOT/'fixture.crt',ROOT/'fixture.key');upstream.socket=context.wrap_socket(upstream.socket,server_side=True)
    threading.Thread(target=upstream.serve_forever,daemon=True).start()
    socks=TCP(('127.0.0.1',0),Socks);threading.Thread(target=socks.serve_forever,daemon=True).start()
    controller=Unix(str(RUN/'controller.sock'),Controller);threading.Thread(target=controller.serve_forever,daemon=True).start()
    sockets=RUN/'sockets';sockets.mkdir(exist_ok=True)
    bridge=None
    if os.getenv('CODEX_ISOLATION')!='1':
        bridge=spawn('bridge',[str(ROOT/'bridge'),'-state-dir',str(RUN/'proxy-state'),'-socket-dir',str(sockets)])
        wait(lambda:(sockets/'admin.sock').exists())
    (RUN/'auth').mkdir(exist_ok=True)
    probe=socket.socket();probe.bind(('127.0.0.1',0));port=probe.getsockname()[1];probe.close();base='http://127.0.0.1:'+str(port)
    cfg={'host':'127.0.0.1','port':port,'auth-dir':str(RUN/'auth'),'api-keys':[key],'remote-management':{'secret-key':key,'disable-control-panel':True},'request-log':False,'usage-statistics-enabled':True,'request-retry':0,'debug':True}
    (RUN/'config.json').write_text(json.dumps(cfg))
    central=spawn('central',['python3',str(ROOT/'network_guard.py'),'--',str(ROOT/'central'),'-config',str(RUN/'config.json'),'-local-model'],{'CPA_CONTAINER_ROUTING':'1','CPA_CONTAINER_SOCKET':str(RUN/'controller.sock'),'CPA_CODEX_EGRESS_DIR':str(sockets),'SSL_CERT_FILE':str(ROOT/'fixture.crt'),'SSL_CERT_DIR':str(RUN/'empty-ca')})
    wait(lambda:call('/healthz')[0]==200)
    if bridge is None:
        code,body=call('/v1/messages',{'model':'test-project-shared','messages':[{'role':'user','content':'claude-isolation-cold-start'}],'max_tokens':8})
        assert code==200 and b'CLAUDE_FIXTURE_OK' in body,(code,body)
        assert not requests and not tunnels
        checks.append('claude-cold-start-without-bridge')
        bridge=spawn('bridge',[str(ROOT/'bridge'),'-state-dir',str(RUN/'proxy-state'),'-socket-dir',str(sockets)])
        wait(lambda:(sockets/'admin.sock').exists())
    memory_start={'central':memory(central.pid),'bridge':memory(bridge.pid)}
    proxy={'id':'a','url':'socks5h://fixture:fixture@127.0.0.1:'+str(socks.server_address[1]),'enabled':True,'max_connections':8}
    assert call('/v8/management/codex/proxies',proxy,'PUT')[0]==200;checks.append('managed-proxy-save')
    code,body=call('/v8/management/codex/oauth',{'provider':'codex','proxy_url':'cpa-socks://a','is_webui':False});assert code==200,(code,body)
    auth=json.loads(body);assert 'auth.openai.com' in auth['url']
    code,body=call('/v8/management/oauth/callback',{'provider':'codex','state':auth['state'],'code':'fictional-code'});assert code==200,(code,body)
    accounts=wait(lambda:json.loads(call('/v8/management/codex/accounts')[1])['accounts']);name=accounts[0]['name'];auth_index=accounts[0]['auth_index'];assert accounts[0]['proxy_id']=='a';checks.append('oauth-code-exchange-saved-binding')
    assert any(x['host']=='auth.openai.com' for x in tunnels)
    models=wait(lambda:json.loads(call('/codex/v1/models')[1]).get('data'));model=next(x['id'] for x in models if x['id']=='gpt-6-sol')
    if os.getenv('CODEX_ISOLATION')=='1':
        exec((ROOT/'isolation.py').read_text(),globals())
    elif os.getenv('CODEX_EXTENDED')=='1':
        exec((ROOT/'extended.py').read_text(),globals())
    else:
        def codex():return call('/v1/responses',{'model':model,'input':'fixture greeting','stream':False})
        code,body=codex();assert code==200 and b'CODEX_FIXTURE_OK' in body,(code,body);checks.append('central-native-codex-model-through-socks')
        def claude():return call('/v1/messages',{'model':'test-project-shared','messages':[{'role':'user','content':'fixture'}],'max_tokens':8})
        code,body=claude();assert code==200 and b'CLAUDE_FIXTURE_OK' in body,(code,body);checks.append('claude-container-route-intact')
        code,body=call('/codex/v1/responses',{'model':model,'input':'fixture stream','stream':True});assert code==200 and b'CODEX_FIXTURE_OK' in body,(code,body);checks.append('dedicated-codex-stream-complete')
        results=[]
        def held_request(): results.append(call('/codex/v1/responses',{'model':model,'input':'fixture hold','stream':False}))
        holders=[threading.Thread(target=held_request,daemon=True) for _ in range(8)]
        for t in holders:t.start()
        wait(lambda:len(hold_started)==8)
        memory_active={'central':memory(central.pid),'bridge':memory(bridge.pid)}
        assert call('/codex/v1/responses',{'model':model,'input':'overflow','stream':False})[0]==429
        assert claude()[0]==200
        hold_release.set()
        for t in holders:t.join(20)
        assert len(results)==8 and all(code==200 and b'CODEX_FIXTURE_OK' in body for code,body in results)
        checks.append('eight-codex-tasks-limit-claude-responsive-all-replies-complete')
        assert call('/codex/v1/responses',{'model':'claude-fixture','input':'must not route'})[0]==400
        checks.append('dedicated-http-namespace-rejects-other-providers')
        before=len(requests);proxy['enabled']=False;assert call('/v8/management/codex/proxies',proxy,'PUT')[0]==200
        code,_=codex();assert code>=400 and len(requests)==before;code,body=claude();assert code==200 and b'CLAUDE_FIXTURE_OK' in body;checks.append('disabled-codex-no-fallback-claude-continues')
        proxy['enabled']=True;assert call('/v8/management/codex/proxies',proxy,'PUT')[0]==200
        assert call('/v0/management/reset-quota',{'auth_index':auth_index})[0]==200
        bridge.terminate();bridge.wait(5);before=len(requests);code,_=codex();assert code>=400 and len(requests)==before;assert claude()[0]==200;checks.append('bridge-stop-no-fallback-claude-continues')
        bridge=spawn('bridge-restart',[str(ROOT/'bridge'),'-state-dir',str(RUN/'proxy-state'),'-socket-dir',str(sockets)])
        wait(lambda:call('/v8/management/codex/proxies')[0]==200)
        assert call('/v0/management/reset-quota',{'auth_index':auth_index})[0]==200
        # Refresh and cooldown reset are distinct native operations.
        code,body=call('/v8/management/credentials/refresh',{'name':name});assert code==200,(code,body);checks.append('native-refresh-through-socks')
        code,body=codex();assert code==200 and b'CODEX_FIXTURE_OK' in body,(code,body);checks.append('bridge-restart-persisted-proxy')
        assert call('/v8/management/codex/accounts/status',{'name':name,'disabled':True},'PATCH')[0]==200
        assert codex()[0]>=400 and claude()[0]==200
        assert call('/v8/management/codex/accounts/status',{'name':name,'disabled':False},'PATCH')[0]==200
        wait(lambda:json.loads(call('/codex/v1/models')[1]).get('data'))
        assert codex()[0]==200
        checks.append('native-account-disable-enable-claude-unaffected')
        assert all(x['atyp']==3 for x in tunnels)
        footprint={'central':memory(central.pid),'bridge':memory(bridge.pid)}
        result={'memory_start':memory_start,'memory_eight_tasks':memory_active,'memory_after_fixture':footprint,'passed':checks,'production_changed':False,'real_accounts_used':False,'central_guard':'unchanged Landlock TCP deny + seccomp UDP/raw deny','network':'none','tunnels':tunnels,'requests':requests}
        (ROOT/'result.json').write_text(json.dumps(result,indent=2));print(json.dumps({'passed':checks}),flush=True)
finally:
    for p in reversed(children):
        if p.poll() is None:
            p.terminate()
            try:p.wait(5)
            except subprocess.TimeoutExpired:p.kill();p.wait()
    for f in logs:f.close()
