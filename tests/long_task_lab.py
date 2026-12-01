"""Fictional one-hour transport lab. Run only in labelled network-none containers.

Real candidate central/bridge/worker binaries and real broker message handler;
fixture registry/readiness, fake credentials, local TLS/SOCKS, no browser.
"""
import base64, datetime, hashlib, http.client, http.server, json, os
from pathlib import Path
import signal, socket, socketserver, sqlite3, ssl, struct, subprocess, sys, threading, time

R=Path('/lab'); RUN=R/'run'; RUN.mkdir(exist_ok=True)
if os.environ.get('CPA_LONG_TASK_FIXTURE')!='fictional-only':raise SystemExit('fixture_only')
sys.path.insert(0,str(R));sys.path.insert(0,str(R/'app'))
from codex_ws_fixture import accept, receive, send_frame, connect
DURATION=int(os.environ.get('TASK_SECONDS','3605'))
CODEX_ONLY=os.environ.get('CODEX_SILENT_ONLY')=='1'
KEY='fictional-long-task-key';PORT=18318
processes={};results={};events=[];lock=threading.RLock()

def ws_message(reader,sock,masked=False):
    from codex_ws_fixture import read_exact
    chunks=[];opcode=None
    while True:
        first,second=read_exact(reader,2);assert not first&112,'unexpected compressed frame'
        size=second&127
        if size==126:size=struct.unpack('!H',read_exact(reader,2))[0]
        elif size==127:size=struct.unpack('!Q',read_exact(reader,8))[0]
        assert size<=16<<20
        mask=read_exact(reader,4) if second&128 else None
        raw=read_exact(reader,size)
        if mask:raw=bytes(v^mask[i%4] for i,v in enumerate(raw))
        op=first&15
        if op==9:send_frame(sock,raw,masked,10);continue
        if op==10:continue
        if op==8:return op,raw
        if op in (1,2):opcode=op
        else:assert op==0 and opcode is not None
        chunks.append(raw)
        if first&128:return opcode,b''.join(chunks)

def saved(name,value):
    p=RUN/name;tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(value,indent=2));tmp.replace(p)

def event(value):
    with lock:
        events.append({'time':time.time(),**value});saved('upstream.json',events)

def demote(uid):
    def apply():os.setgroups([]);os.setgid(uid);os.setuid(uid)
    return apply

def spawn(name,args,uid=None,env=None,data=None):
    out=(RUN/(name+'.log')).open('wb')
    p=subprocess.Popen(args,stdout=out,stderr=out,stdin=subprocess.PIPE if data else subprocess.DEVNULL,
        preexec_fn=demote(uid) if uid else None,env={**os.environ,**(env or {})})
    if data:p.stdin.write(json.dumps(data).encode());p.stdin.close()
    processes[name]=p.pid;saved('pids.json',processes);return p

def wait(fn,timeout=50):
    until=time.monotonic()+timeout
    while time.monotonic()<until:
        try:
            v=fn()
            if v:return v
        except (OSError,ValueError):pass
        time.sleep(.2)
    raise RuntimeError('fixture readiness timed out')

def jwt():
    enc=lambda v:base64.urlsafe_b64encode(json.dumps(v).encode()).decode().rstrip('=')
    return enc({'alg':'none'})+'.'+enc({'email':'long-codex@example.invalid','https://api.openai.com/auth':{'chatgpt_account_id':'fixture-codex','chatgpt_plan_type':'plus'}})+'.'

def complete_response(text):
    return {'id':'resp_fixture','object':'response','status':'completed','model':'gpt-6-sol',
        'output':[{'type':'message','role':'assistant','content':[{'type':'output_text','text':text}]}],
        'usage':{'input_tokens':1,'output_tokens':1,'total_tokens':2}}

def case_from(body):
    text=json.dumps(body)
    for name in ['ws-active','ws-silent','http-active','http-silent','http-late']:
        if 'LONG:'+name in text:return name
    return 'smoke'

class Upstream(http.server.BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(self,*args):pass
    def reply(self,value):
        b=json.dumps(value).encode();self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
    def do_GET(self):
        if self.headers.get('Upgrade','').lower()!='websocket':
            self.reply({'ip':'192.0.2.1','success':True,'timezone':{'id':'Etc/UTC'}});return
        accept(self)
        try:
            op,b=ws_message(self.rfile,self.connection);body=json.loads(b);case=case_from(body)
            event({'kind':'start','transport':'websocket','case':case})
            start=time.monotonic();count=0
            send_frame(self.connection,{'type':'response.created','response':{'id':'resp_fixture','object':'response','status':'in_progress','output':[]}})
            while time.monotonic()-start<DURATION:
                if case=='ws-active':
                    send_frame(self.connection,{'type':'response.output_text.delta','delta':'x'*1024,'response_id':'resp_fixture','output_index':0,'content_index':0});count+=1
                time.sleep(min(10,max(0,DURATION-(time.monotonic()-start))))
            send_frame(self.connection,{'type':'response.completed','response':complete_response('x'*(count*1024)+'OK')})
            event({'kind':'complete','case':case,'duration':time.monotonic()-start,'chunks':count})
        except (OSError,EOFError,ValueError) as e:event({'kind':'disconnect','transport':'websocket','error':type(e).__name__})
        finally:self.close_connection=True
    def do_POST(self):
        raw=self.rfile.read(int(self.headers.get('Content-Length',0)))
        if self.path.endswith('/oauth/token'):
            self.reply({'access_token':'fictional-access','refresh_token':'fictional-refresh','id_token':jwt(),'expires_in':864000});return
        body=json.loads(raw)
        claude=os.environ.get('ROLE')=='claude';case=case_from(body)
        duration=0 if case=='smoke' else DURATION;start=time.monotonic();count=0
        event({'kind':'start','provider':'claude' if claude else 'codex','case':case,'stream':body.get('stream')})
        try:
            if case=='http-late':time.sleep(duration)
            if claude and not body.get('stream'):
                self.reply({'id':'msg_fixture','type':'message','role':'assistant','model':'claude-sonnet-4-6',
                    'content':[{'type':'text','text':'OK'}],'stop_reason':'end_turn','usage':{'input_tokens':1,'output_tokens':1}})
            else:
                self.send_response(200);self.send_header('Content-Type','text/event-stream');self.send_header('Connection','close');self.end_headers()
                def emit(kind,**fields):
                    self.wfile.write(('event: '+kind+'\ndata: '+json.dumps({'type':kind,**fields})+'\n\n').encode());self.wfile.flush()
                if claude:
                    emit('message_start',message={'id':'msg_fixture','type':'message','role':'assistant','model':'claude-sonnet-4-6','content':[],'usage':{'input_tokens':1,'output_tokens':0}})
                    emit('content_block_start',index=0,content_block={'type':'text','text':''})
                else:emit('response.created',response={'id':'resp_fixture','object':'response','status':'in_progress','output':[]})
                while time.monotonic()-start<duration:
                    if case=='http-active':
                        if claude:emit('content_block_delta',index=0,delta={'type':'text_delta','text':'x'*1024})
                        else:emit('response.output_text.delta',delta='x'*1024,response_id='resp_fixture',output_index=0,content_index=0)
                        count+=1
                    time.sleep(min(10,max(0,duration-(time.monotonic()-start))))
                if claude:
                    emit('content_block_delta',index=0,delta={'type':'text_delta','text':'OK'})
                    emit('content_block_stop',index=0);emit('message_delta',delta={'stop_reason':'end_turn','stop_sequence':None},usage={'output_tokens':1});emit('message_stop')
                else:emit('response.completed',response=complete_response('x'*(count*1024)+'OK'))
                self.close_connection=True
            event({'kind':'complete','provider':'claude' if claude else 'codex','case':case,'duration':time.monotonic()-start,'chunks':count})
        except (OSError,ValueError) as e:
            event({'kind':'disconnect','case':case,'error':type(e).__name__,'duration':time.monotonic()-start});self.close_connection=True

def exact(c,n):
    b=b''
    while len(b)<n:
        p=c.recv(n-len(b))
        if not p:raise EOFError()
        b+=p
    return b

class Socks(socketserver.BaseRequestHandler):
    def handle(self):
        c=self.request;other=None
        try:
            c.settimeout(20);v,n=exact(c,2);methods=exact(c,n);assert v==5 and 2 in methods;c.sendall(b'\x05\x02')
            v,n=exact(c,2);user=exact(c,n);password=exact(c,exact(c,1)[0]);assert user==password==b'fixture';c.sendall(b'\x01\x00')
            v,cmd,_,kind=exact(c,4);assert cmd==1 and kind==3
            host=exact(c,exact(c,1)[0]).decode();port=struct.unpack('!H',exact(c,2))[0]
            assert host in ['api.anthropic.com','platform.claude.com','api.ipify.org','ipwho.is','www.cloudflare.com','auth.openai.com','chatgpt.com','api.openai.com'] and port==443
            event({'kind':'socks','host':host,'port':port})
            other=socket.create_connection(('127.0.0.1',19443));c.sendall(b'\x05\x00\x00\x01\x7f\x00\x00\x01\x00\x00');c.settimeout(None);other.settimeout(None)
            def copy(a,b):
                try:
                    while True:
                        data=a.recv(65536)
                        if not data:break
                        b.sendall(data)
                except OSError:pass
                finally:
                    try:b.shutdown(socket.SHUT_WR)
                    except OSError:pass
            t=threading.Thread(target=copy,args=(other,c),daemon=True);t.start();copy(c,other);t.join(4000)
        except (OSError,EOFError,AssertionError):pass
        finally:
            if other:other.close()

class TCP(socketserver.ThreadingTCPServer):allow_reuse_address=True;daemon_threads=True

def mock_start():
    server=http.server.ThreadingHTTPServer(('127.0.0.1',19443),Upstream)
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.load_cert_chain(R/'fixture.crt',R/'fixture.key');server.socket=ctx.wrap_socket(server.socket,server_side=True)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    socks=TCP(('127.0.0.1',19080),Socks);threading.Thread(target=socks.serve_forever,daemon=True).start()

def claude_start():
    mock_start()
    for p,uid,mode in [('/state',1001,0o700),('/run/network',0,0o755),('/run/network/live',1002,0o755)]:
        Path(p).mkdir(parents=True,exist_ok=True);os.chown(p,uid,uid);os.chmod(p,mode)
    state=Path('/state');(state/'retention.json').write_text(json.dumps({'runtime':{'architecture':'arm64','os_release_sha256':hashlib.sha256(Path('/etc/os-release').read_bytes()).hexdigest()}}))
    token={'owner':'A','revision':1,'token':{'access_token':'sk-ant-oat01-offline-A-long','refresh_token':'offline-refresh-A-long','expired':(datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(days=10)).isoformat(),'email':'claude-long@example.invalid','account_uuid':'fictional-account','organization_uuid':'fictional-org'}}
    (state/'native-auth.json').write_text(json.dumps(token))
    for p in state.iterdir():os.chown(p,1001,1001);os.chmod(p,0o600)
    proof=Path('/run/network/firewall.json');proof.write_text(json.dumps({'config_sha256':'fictional-loopback-only','egress_manager':'go','egress_uid':1002,'fixture_network':'docker network none'}));proof.chmod(0o644)
    env={'OFFLINE_CENTRAL_REFRESH':'1','FIXTURE_OWNER':'A','CPA_PROVIDER':'claude-subscription','PROXY_CONFIG_SHA256':'fictional-loopback-only','ENVIRONMENT_ID':'fictional-long-environment','SSL_CERT_FILE':str(R/'fixture.crt'),'SSL_CERT_DIR':'/lab/no-other-ca'}
    network={'owner':'A','provider':'claude-subscription','proxy_ip':'127.0.0.1','proxy_port':19080,'username':'fixture','password':'fixture','check_mode':'https_exit','expected_egress':'192.0.2.1','timezone':'Etc/UTC'}
    spawn('claude-network',['/opt/native/worker','network-serve'],1002,env,network)
    wait(lambda:json.loads(Path('/run/network/live/status.json').read_text()).get('healthy'))
    spawn('claude-worker',['/opt/native/worker','serve'],1001,env)
    wait(lambda:Path('/tmp/native-worker.sock').exists());saved('ready.json',{'ready':True})

def api(path,body=None,method=None,timeout=45):
    c=http.client.HTTPConnection('127.0.0.1',PORT,timeout=timeout)
    c.request(method or ('POST' if body is not None else 'GET'),path,json.dumps(body) if body is not None else None,{'Authorization':'Bearer '+KEY,'Content-Type':'application/json'})
    r=c.getresponse();data=r.read();status=r.status;c.close();return status,data

def broker_start():
    import broker
    from maintenance import MaintenanceGate
    from types import SimpleNamespace
    ident=os.environ.get('CLAUDE_CONTAINER','unused');host=os.environ.get('CLAUDE_HOSTNAME','unused')
    db=RUN/'broker.sqlite'
    con=sqlite3.connect(db);con.execute('CREATE TABLE attempts(id TEXT,run TEXT,owner TEXT,container TEXT,state TEXT,status INTEGER,response TEXT,started INTEGER,stop_reason TEXT,usage TEXT,input_sha256 TEXT,ingress_sha256 TEXT,finished INTEGER)');con.close()
    fake=SimpleNamespace(stopping=threading.Event(),gate=MaintenanceGate(),registry=SimpleNamespace(get=lambda slug:{'owner':'A','provider':'claude-subscription'}),
        connect=lambda:sqlite3.connect(db),status=lambda owner:{'ready':True,'container':ident,'reason':'fixture-ready'},inspect=lambda owner:{'Config':{'Hostname':host}})
    class Handler(broker.Handler):
        def do_POST(self):
            if self.path=='/admin/list':
                self.rfile.read(int(self.headers.get('Content-Length',0)))
                if CODEX_ONLY:return self.answer(200,{'projects':[]})
                return self.answer(200,{'projects':[{'slug':'a','identity':{'email':'claude-long@example.invalid'},'models':['claude-sonnet-4-6'],'ready':True,'routing':{'disabled':False,'weight':1,'priority':0},'state':{'authorized':True,'expires':'2030-01-01T00:00:00Z'}}]})
            return super().do_POST()
    sock=RUN/'controller.sock';sock.unlink(missing_ok=True)
    server=broker.Server(str(sock),Handler);server.broker=fake;sock.chmod(0o666)
    threading.Thread(target=server.serve_forever,daemon=True).start()

def central_start():
    mock_start();broker_start()
    for name in ['sockets','auth']:
        p=RUN/name;p.mkdir();os.chown(p,1001,1001)
    cfg={'host':'127.0.0.1','port':PORT,'auth-dir':str(RUN/'auth'),'api-keys':[KEY],
        'remote-management':{'secret-key':KEY,'disable-control-panel':True},'request-retry':0,'request-log':False,'debug':False}
    (RUN/'config.json').write_text(json.dumps(cfg))
    spawn('codex-bridge',[str(R/'bridge'),'-socket-dir',str(RUN/'sockets'),'-state-dir',str(RUN/'proxy-state')],1001)
    wait(lambda:(RUN/'sockets/admin.sock').exists())
    spawn('central',['python3','-B',str(R/'app/linux/network_guard.py'),'--',str(R/'central'),'-config',str(RUN/'config.json'),'-local-model'],1001,
        {'CPA_CONTAINER_ROUTING':'1','CPA_CONTAINER_SOCKET':str(RUN/'controller.sock'),'CPA_CODEX_EGRESS_DIR':str(RUN/'sockets'),'SSL_CERT_FILE':str(R/'fixture.crt'),'SSL_CERT_DIR':'/lab/no-other-ca'})
    wait(lambda:api('/healthz')[0]==200)
    assert api('/v8/management/codex/proxies',{'id':'a','url':'socks5h://fixture:fixture@127.0.0.1:19080','enabled':True,'max_connections':8},'PUT')[0]==200
    code,raw=api('/v8/management/codex/oauth',{'provider':'codex','proxy_url':'cpa-socks://a','is_webui':False});assert code==200,(code,raw)
    state=json.loads(raw)['state'];assert api('/v8/management/oauth/callback',{'provider':'codex','state':state,'code':'fictional'})[0]==200
    wait(lambda:any(x['id']=='gpt-6-sol' for x in (json.loads(api('/codex/v1/models')[1]).get('data') or [])))
    # Enable native WebSocket transport only for this synthetic auth file.
    path=next((RUN/'auth').glob('*.json'))
    assert api('/v0/management/auth-files/fields',{'name':path.name,'websockets':True},'PATCH')[0]==200
    for provider in (['codex'] if CODEX_ONLY else ['claude','codex']):
        code,data=api('/v1/messages' if provider=='claude' else '/codex/v1/responses',payload(provider,'smoke'))
        assert code==200 and b'OK' in data,(provider,code,data[:500])
    saved('ready.json',{'ready':True,'duration':DURATION})

def payload(provider,case):
    msg='LONG:'+case+' '+('d'*65536 if case!='smoke' else '')
    if provider=='claude':return {'model':'claude-sonnet-4-6','max_tokens':16384,'stream':case!='http-late' and case!='smoke','messages':[{'role':'user','content':msg}]}
    return {'model':'gpt-6-sol','input':[{'role':'user','content':msg}],'stream':case!='http-late' and case!='smoke'}

def run_case(provider,case):
    started=time.monotonic();name=provider+'-'+case;record={'provider':provider,'case':case,'started_at':time.time()}
    with lock:results[name]={'state':'running',**record};saved('results.json',results)
    try:
        if case.startswith('ws-'):
            sock,reader=connect(PORT,'/codex/v1/responses',KEY);sock.settimeout(DURATION+180)
            try:
                send_frame(sock,{'type':'response.create',**payload(provider,case)},True)
                size=0;end=False;count=0
                while True:
                    op,raw=ws_message(reader,sock,True);size+=len(raw)
                    if op==9:send_frame(sock,raw,True,10);continue
                    if op==8:raise RuntimeError('websocket closed before terminal event')
                    data=json.loads(raw);count+=1
                    if data.get('type')=='error':raise RuntimeError(str(data)[:500])
                    if data.get('type') in ['response.completed','response.done']:end=True;break
                record.update(status=101,bytes=size,events=count,terminal=end)
            finally:reader.close();sock.close()
        else:
            code,raw=api('/v1/messages' if provider=='claude' else '/codex/v1/responses',payload(provider,case),timeout=DURATION+180)
            terminal=(b'message_stop' in raw if provider=='claude' else b'response.completed' in raw) if case!='http-late' else b'OK' in raw
            record.update(status=code,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),terminal=terminal)
            assert code==200 and terminal,(code,raw[-500:])
        assert time.monotonic()-started>=DURATION-1,'completed before scheduled long duration'
        record['state']='passed'
    except Exception as e:record.update(state='failed',error=str(e)[:1000])
    record['elapsed_seconds']=round(time.monotonic()-started,3)
    with lock:results[name]=record;saved('results.json',results)

def drive():
    wait(lambda:(RUN/'start-tasks').exists(),3600)
    saved('phase.json',{'phase':'tasks','started_at':time.time()})
    cases=[(p,c) for p in ['claude','codex'] for c in ['http-active','http-silent','http-late']]+[('codex','ws-active'),('codex','ws-silent')]
    if CODEX_ONLY:cases=[('codex','ws-silent')]
    threads=[threading.Thread(target=run_case,args=x,daemon=True) for x in cases]
    for t in threads:t.start()
    deadline=time.monotonic()+DURATION+210
    while any(t.is_alive() for t in threads) and time.monotonic()<deadline:time.sleep(1)
    saved('phase.json',{'phase':'cooldown','started_at':time.time(),'all_finished':all(not t.is_alive() for t in threads)})
    time.sleep(int(os.environ.get('COOLDOWN_SECONDS','120')))
    saved('done.json',{'complete':all(not t.is_alive() for t in threads),'cases':len(results),'duration_seconds':DURATION})

if __name__=='__main__':
    processes['fixture-and-broker']=os.getpid();saved('pids.json',processes)
    os.chmod(RUN,0o777)
    if os.environ['ROLE']=='claude':claude_start()
    else:central_start();threading.Thread(target=drive,daemon=True).start()
    while True:time.sleep(1)
