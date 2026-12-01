"""Additional checks executed in the existing fictional isolated binary fixture."""
import gzip
import hashlib
from codex_ws_fixture import connect as ws_connect, complete as ws_complete

def claude():
    return call('/v1/messages', {'model':'test-project-shared','messages':[{'role':'user','content':'fixture'}],'max_tokens':8})

def model_request_count():
    return sum(item['path']!='/oauth/token' for item in requests)

# These Codex-only transports are deliberately outside the candidate contract.
before=model_request_count()
for path in ['/v1/live','/v1/realtime','/v1/realtime/calls','/v1/alpha/search','/backend-api/codex/alpha/search']:
    assert call(path,{},'POST')[0]==501,path
assert model_request_count()==before and claude()[0]==200
checks.append('unvalidated-codex-transports-blocked-claude-continues')

# Decoded-size enforcement includes a highly compressed request.
payload=gzip.compress(json.dumps({'model':model,'input':'X'*(33<<20)}).encode())
req=urllib.request.Request(base+'/codex/v1/responses',data=payload,headers={'Content-Encoding':'gzip','Content-Type':'application/json','Authorization':'Bearer '+key})
before=model_request_count()
try:
    urllib.request.urlopen(req,timeout=20)
    raise AssertionError('oversized body accepted')
except urllib.error.HTTPError as e:
    assert e.code==413,(e.code,e.read())
assert model_request_count()==before
checks.append('compressed-oversized-body-rejected-before-upstream')

# Native direct alias and mixed large/small replies share the same admission cap.
usage=[];sampling=threading.Event()
def sample_memory():
    while not sampling.is_set():
        usage.append({'central':memory(central.pid),'bridge':memory(bridge.pid)})
        sampling.wait(.02)
sampler=threading.Thread(target=sample_memory,daemon=True);sampler.start()
results=[]
def mixed(i):
    path='/backend-api/codex/responses' if i%2 else '/codex/v1/responses'
    status,body=call(path,{'model':model,'input':'fixture large' if i%2 else 'fixture greeting','stream':False})
    if status==200:
        decoded=json.loads(body)
        text=decoded['output'][0]['content'][0]['text']
        expected='X'*(2<<20) if i%2 else 'CODEX_FIXTURE_OK'
        assert text==expected
    results.append({'case':i,'status':status,'bytes':len(body),'sha256':hashlib.sha256(body).hexdigest()})
jobs=[threading.Thread(target=mixed,args=(i,),daemon=True) for i in range(6)]
for job in jobs:job.start()
assert claude()[0]==200
for job in jobs:job.join(30)
sampling.set();sampler.join(2)
assert len(results)==6 and all(r['status']==200 for r in results),results
checks.append('native-alias-mixed-2MiB-replies-intact-claude-responsive')

# Enable native WS only for the fictional credential using the original manager.
status,body=call('/v0/management/auth-files/fields',{'name':name,'websockets':True},'PATCH')
assert status==200,(status,body)
ws,stream=ws_connect(port,'/codex/v1/responses',key)
try:
    first=ws_complete(ws,stream,'fixture websocket one',model)
    second=ws_complete(ws,stream,'fixture websocket two',model)
    assert b'WS_FIXTURE_OK' in json.dumps(first+second).encode()
    assert len(ws_events)>=2,ws_events
    assert any(x.get('transport')=='websocket' for x in requests)
finally:
    stream.close();ws.close()
checks.append('native-websocket-two-turns-through-socks')

# Disconnect an active downstream task, then establish a fresh independent task.
ws,stream=ws_connect(port,'/codex/v1/responses',key)
send_frame(ws,{'type':'response.create','model':model,'input':[{'role':'user','content':'fixture cancel'}],'stream':True},True)
wait(lambda:any('fixture cancel' in json.dumps(e) for e in ws_events))
ws.shutdown(socket.SHUT_RDWR);stream.close();ws.close()
assert claude()[0]==200
ws,stream=ws_connect(port,'/codex/v1/responses',key)
try:
    events=ws_complete(ws,stream,'fixture after disconnect',model)
    assert b'WS_FIXTURE_OK' in json.dumps(events).encode()
finally:
    stream.close();ws.close()
checks.append('websocket-disconnect-followed-by-new-task')

idle=[]
try:
    for _ in range(8):idle.append(ws_connect(port,'/codex/v1/responses',key))
    assert call('/codex/v1/responses')[0]==429
    assert call('/codex/v1/models')[0]==200 and claude()[0]==200
finally:
    for client, reader in idle:
        client.shutdown(socket.SHUT_RDWR);reader.close();client.close()
# The native handlers must release the session permits after disconnect.
wait(lambda:call('/codex/v1/responses')[0]!=429)
checks.append('websocket-session-budget-released-model-list-and-claude-independent')

bridge.terminate();bridge.wait(5)
assert claude()[0]==200
bridge=spawn('bridge-extended-restart',[str(ROOT/'bridge'),'-state-dir',str(RUN/'proxy-state'),'-socket-dir',str(sockets)])
wait(lambda:call('/v8/management/codex/proxies')[0]==200)
assert call('/v0/management/reset-quota',{'auth_index':auth_index})[0]==200
ws,stream=ws_connect(port,'/codex/v1/responses',key)
try:
    events=ws_complete(ws,stream,'fixture websocket after bridge restart',model)
    assert b'WS_FIXTURE_OK' in json.dumps(events).encode()
finally:
    stream.close();ws.close()
checks.append('native-websocket-new-task-after-bridge-restart')

result={'passed':checks,'production_changed':False,'real_accounts_used':False,'network':'none',
        'memory_start':memory_start,'memory_peak_sampled':{p:max(v[p]['VmRSS_KiB'] for v in usage) for p in ('central','bridge')},
        'memory_after':{'central':memory(central.pid),'bridge':memory(bridge.pid)},'large_reply_results':results,
        'websocket_requests':ws_events,'requests':requests,'tunnels':tunnels,
        'one_hour_elapsed_test':False}
(ROOT/'result.json').write_text(json.dumps(result,indent=2))
print(json.dumps({'passed':checks}),flush=True)
