"""Real NewAPI -> candidate CPA -> bridge -> loopback SOCKS/TLS, fictional auth only."""
import concurrent.futures, http.client, json, os, socket, threading, time, urllib.request, urllib.error
from pathlib import Path
import long_task_lab as lab

BASE=lab.Upstream
class Upstream(BASE):
    def do_POST(self):
        if self.path.endswith('/oauth/token'):return super().do_POST()
        raw=self.rfile.read(int(self.headers.get('Content-Length',0)))
        body=json.loads(raw);text=json.dumps(body)
        if 'FIXTURE_ERROR' in text:
            lab.event({'kind':'expected-error','status':429})
            data=json.dumps({'error':{'message':'FICTIONAL_RATE_LIMIT','type':'rate_limit_error','code':'rate_limit_exceeded'}}).encode()
            self.send_response(429);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data);return
        if 'FIXTURE_CANCEL' in text:
            self.send_response(200);self.send_header('Content-Type','text/event-stream');self.send_header('Connection','close');self.end_headers()
            start=time.monotonic()
            try:
                while time.monotonic()-start<30:
                    value={'type':'response.output_text.delta','delta':'x','response_id':'resp_fixture','output_index':0,'content_index':0}
                    self.wfile.write(('data: '+json.dumps(value)+'\n\n').encode());self.wfile.flush();time.sleep(.1)
            except OSError:lab.event({'kind':'cancel-disconnected','elapsed':time.monotonic()-start})
            finally:self.close_connection=True
            return
        # Reuse the existing transport fixture without reading its body twice.
        import io
        self.rfile=io.BytesIO(raw)
        return super().do_POST()

lab.Upstream=Upstream
lab.processes['fixture-and-broker']=os.getpid();lab.saved('pids.json',lab.processes)
os.chmod(lab.RUN,0o777)  # Disposable fixture workspace shared with the unprivileged bridge.
lab.central_start()
NPORT=18319
env={'PORT':str(NPORT),'SESSION_SECRET':'fictional-newapi-secret','SQLITE_PATH':str(lab.RUN/'newapi.db')+'?_pragma=busy_timeout(30000)&_pragma=journal_mode(WAL)&_txlock=immediate',
     'RELAY_TIMEOUT':'0','RELAY_RESPONSE_HEADER_TIMEOUT':'3900','STREAMING_TIMEOUT':'3900','SYNC_FREQUENCY':'3600'}
lab.spawn('newapi',[str(lab.R/'newapi'),'--log-dir',str(lab.RUN/'newapi-logs')],env=env)
headers={'Content-Type':'application/json'}
def call(path,body=None,method=None):
    q=urllib.request.Request('http://127.0.0.1:'+str(NPORT)+path,data=json.dumps(body).encode() if body is not None else None,headers=headers,method=method)
    with urllib.request.urlopen(q,timeout=30) as r:v=json.load(r)
    assert v.get('success'),(path,v)
    return v.get('data')
lab.wait(lambda:call('/api/setup') is not None)
password='Only-Fictional-NewAPI-128!'
call('/api/setup',{'username':'fixture','password':password,'confirmPassword':password,'SelfUseModeEnabled':True})
login=call('/api/user/login',{'username':'fixture','password':password});headers['Authorization']='Bearer '+login['access_token']
for key,value in [('ModelRatio','{"gpt-6-sol":1}'),('CompletionRatio','{"gpt-6-sol":1}'),('RetryTimes','0')]:call('/api/option/',{'key':key,'value':value},'PUT')
call('/api/channel/',{'mode':'single','channel':{'name':'Fictional Codex CPA','type':1,'key':lab.KEY,'base_url':'http://127.0.0.1:'+str(lab.PORT)+'/codex','models':'gpt-6-sol','group':'default','status':1,'auto_ban':0,'setting':json.dumps({'responses_websocket_enabled':True})}})
call('/api/token/',{'name':'fictional-codex','expired_time':-1,'unlimited_quota':True,'group':'default'})
item=call('/api/token/')['items'][0];token=call('/api/token/'+str(item['id'])+'/key',{})['key']
model_headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'}
results={}
def http_case(name,body):
    start=time.monotonic();c=http.client.HTTPConnection('127.0.0.1',NPORT,timeout=lab.DURATION+120)
    try:
        c.request('POST','/v1/responses',json.dumps(body),model_headers);r=c.getresponse();raw=r.read()
        assert r.status==200,(r.status,raw[:1000])
        assert b'OK' in raw and (not body.get('stream') or b'response.completed' in raw),raw[-1000:]
        return {'state':'passed','status':r.status,'bytes':len(raw),'elapsed_seconds':round(time.monotonic()-start,3)}
    finally:c.close()
def ws_case():
    start=time.monotonic();s,f=lab.connect(NPORT,'/v1/responses',token);s.settimeout(lab.DURATION+120)
    try:
        lab.send_frame(s,{'type':'response.create',**lab.payload('codex','ws-silent')},True)
        count=0
        while True:
            op,data=lab.ws_message(f,s,True);assert op==1,(op,data)
            event=json.loads(data);assert event.get('type')!='error',event
            count+=1
            if event.get('type')=='response.completed':
                assert 'OK' in json.dumps(event)
                return {'state':'passed','events':count,'elapsed_seconds':round(time.monotonic()-start,3)}
    finally:f.close();s.close()

lab.saved('phase.json',{'phase':'newapi-tasks','started_at':time.time()})
results['ordinary']=http_case('ordinary',lab.payload('codex','smoke'));lab.saved('results.json',results)
def run(name,fn):
    try:r=fn()
    except Exception as e:r={'state':'failed','error':str(e)[:1800]}
    with lab.lock:results[name]=r;lab.saved('results.json',results)
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
    jobs=[pool.submit(run,'stream-silent',lambda:http_case('stream-silent',lab.payload('codex','http-silent'))),
          pool.submit(run,'delayed-headers',lambda:http_case('delayed-headers',lab.payload('codex','http-late'))),
          pool.submit(run,'websocket-silent',ws_case)]
    for j in jobs:j.result()
# Cancellation and error use the same actual relay, without repeating real model calls.
def cancel():
    s=socket.create_connection(('127.0.0.1',NPORT));s.settimeout(20)
    body=json.dumps({'model':'gpt-6-sol','input':'FIXTURE_CANCEL','stream':True}).encode()
    s.sendall(('POST /v1/responses HTTP/1.1\r\nHost: localhost\r\nAuthorization: Bearer '+token+'\r\nContent-Type: application/json\r\nContent-Length: '+str(len(body))+'\r\n\r\n').encode()+body)
    received=s.recv(65536);assert b'200' in received,received[:500]
    s.shutdown(socket.SHUT_RDWR);s.close()
    lab.wait(lambda:any(x.get('kind')=='cancel-disconnected' for x in lab.events),timeout=15)
    return {'state':'passed','upstream_disconnected':True}
run('cancel',cancel)
def error():
    c=http.client.HTTPConnection('127.0.0.1',NPORT,timeout=20)
    try:
        c.request('POST','/v1/responses',json.dumps({'model':'gpt-6-sol','input':'FIXTURE_ERROR','stream':False}),model_headers);r=c.getresponse();b=r.read()
        assert r.status==429 and b'FICTIONAL_RATE_LIMIT' in b,(r.status,b[:1000])
        return {'state':'passed','status':r.status,'message_preserved':True,'raw_bytes_equal_required':False}
    finally:c.close()
run('429-error',error)
lab.saved('done.json',{'complete':all(v['state']=='passed' for v in results.values()),'cases':len(results),'real_accounts_used':False,'production_changed':False,'newapi_timeouts':env,'duration_seconds':lab.DURATION})
assert all(v['state']=='passed' for v in results.values()),results
