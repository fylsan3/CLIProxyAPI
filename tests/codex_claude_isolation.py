"""Focused bridge/Claude independence check, using the fictional binary harness."""
import hashlib

observations=[]
central_pid=central.pid

def model_calls():
    return sum(item['path']!='/oauth/token' for item in requests)

def claude(stage):
    count=model_calls(); receipts=len(controller_requests)
    status,body=call('/v1/messages',{'model':'test-project-shared','messages':[{'role':'user','content':'claude-isolation-'+stage}],'max_tokens':8})
    assert status==200 and b'CLAUDE_FIXTURE_OK' in body,(stage,status,body)
    assert central.poll() is None and central.pid==central_pid
    assert model_calls()==count,'Claude request reached the Codex upstream'
    assert any(r['path']=='/v1/messages' and r['claude_marker_seen'] for r in controller_requests[receipts:])
    observations.append({'stage':stage,'claude_status':status,'container_route_receipt':True,'central_pid':central.pid,'reply_sha256':hashlib.sha256(body).hexdigest()})

def codex():
    return call('/codex/v1/responses',{'model':model,'input':'fictional codex isolation probe','stream':False})

claude('bridge-running')
proxy['enabled']=False
assert call('/v8/management/codex/proxies',proxy,'PUT')[0]==200
before=model_calls();status,_=codex()
assert status>=400 and model_calls()==before
claude('codex-proxy-disabled')
checks.append('disabled-codex-proxy-does-not-change-claude-route')
proxy['enabled']=True
assert call('/v8/management/codex/proxies',proxy,'PUT')[0]==200
assert call('/v0/management/reset-quota',{'auth_index':auth_index})[0]==200

# A Claude stream remains in flight across a stopped and then killed bridge.
stream_result=[]
def streaming():
    try:
        stream_result.append(call('/v1/messages',{'model':'test-project-shared','messages':[{'role':'user','content':'claude-isolation-stream'}],'max_tokens':8,'stream':True}))
    except Exception as e:stream_result.append((0,str(e).encode()))
thread=threading.Thread(target=streaming,daemon=True);thread.start()
wait(claude_stream_started.is_set)
bridge.send_signal(signal.SIGSTOP)
try:
    claude('bridge-frozen')
    checks.append('frozen-bridge-claude-new-request-succeeds')
finally:
    bridge.kill();bridge.wait(5)
before=model_calls();status,_=codex()
assert status>=400 and model_calls()==before
claude('bridge-crashed')
claude_stream_release.set();thread.join(10)
assert len(stream_result)==1,stream_result
status,body=stream_result[0]
assert status==200 and b'CLAUDE_' in body and b'ISOLATION_OK' in body and b'message_stop' in body,(status,body)
observations.append({'stage':'stream-across-freeze-and-crash','claude_status':status,'central_pid':central.pid,'reply_sha256':hashlib.sha256(body).hexdigest(),'terminal_message_stop':True})
checks.append('claude-inflight-stream-completes-across-bridge-freeze-and-crash')
checks.append('crashed-bridge-codex-fails-without-direct-fallback')

# A broken installation policy must fail only the bridge process.
bad=RUN/'invalid-policy.json';bad.write_text('not valid JSON')
failed=spawn('bridge-invalid-policy',[str(ROOT/'bridge'),'-state-dir',str(RUN/'proxy-state'),'-socket-dir',str(sockets),'-egress-policy',str(bad)])
assert failed.wait(5)!=0
claude('bridge-start-rejected')
checks.append('bridge-start-failure-claude-continues')

bridge=spawn('bridge-isolation-restart',[str(ROOT/'bridge'),'-state-dir',str(RUN/'proxy-state'),'-socket-dir',str(sockets)])
wait(lambda:call('/v8/management/codex/proxies')[0]==200)
assert call('/v0/management/reset-quota',{'auth_index':auth_index})[0]==200
status,body=codex();assert status==200 and b'CODEX_FIXTURE_OK' in body,(status,body)
claude('bridge-recovered')
checks.append('bridge-recovery-restores-only-codex-no-central-restart')

# The shipped bridge rejects Anthropic targets before SOCKS dialing.
before=len(tunnels)
for host in ('api.anthropic.com:443','claude.ai:443'):
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as c:
        c.settimeout(2);c.connect(str(sockets/'egress.sock'))
        c.sendall((json.dumps({'proxy':'a','address':host})+'\n').encode())
        assert c.recv(1)==b'\x01'
assert len(tunnels)==before
assert not any(r.get('claude_marker_seen') for r in requests)
checks.append('anthropic-targets-rejected-by-shared-bridge')

result={'passed':checks,'observations':observations,'controller_receipts':controller_requests,
        'upstream_requests':requests,'tunnels':tunnels,'central_restarted':False,
        'real_accounts_used':False,'production_changed':False,'network':'none',
        'claude_backend':'simulated container controller over separate Unix socket',
        'host_systemd_boot_tested':False,
        'tested_binaries':{name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in ('central','bridge')}}
(ROOT/'result.json').write_text(json.dumps(result,indent=2))
print(json.dumps({'passed':checks}),flush=True)
