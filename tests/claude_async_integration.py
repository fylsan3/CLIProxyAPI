"""New async routes only: real central + real CLI, fictional accounts and mock replies."""
import json,os,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'examples'))
from claude_code_async_client import ClaudeTasksClient
from claude_code_client import APIError

def run(broker,containers,port,key,key2,report,docker,wait,cli_pids,idle,request_http):
    client=ClaudeTasksClient('http://127.0.0.1:'+str(port),key)
    other=ClaudeTasksClient('http://127.0.0.1:'+str(port),key2)
    cases=report['cases'];base='/v1/claude-code/tasks'
    payload={'account':'a','prompt':'Please only reply OK','model':'claude-sonnet-4-6'}
    assert request_http(port,base,payload)[0]==401
    cases['async_requires_API_key']=True
    auth_hash=docker('exec',containers['A'],'sha256sum','/state/native-auth.json')
    docker('exec',containers['A'],'sh','-c','echo 20 > /tmp/model-delay')
    start=time.monotonic();task=client.submit('a',payload['prompt'],payload['model']);elapsed=time.monotonic()-start
    assert elapsed<3 and task['id'] and not task['cleanup_complete'],task
    report['submission_seconds']=round(elapsed,3)
    ident=task['id'];assert client.result(ident)['finished'] is False
    wait(lambda:cli_pids('a'))
    for method in (other.status,other.result,other.cancel):
        try:method(ident);raise AssertionError('other key accepted')
        except APIError as e:assert e.status==404
    cases['submission_returns_before_reply_and_other_key_cannot_access']=True
    # Returning from submit and closing its HTTP connection must not cancel the task.
    assert client.status(ident)['state']=='running'
    assert request_http(port,base,payload,key)[0]==409
    assert broker.gate.status('A')['admitted_requests']==1
    cases['disconnected_submit_keeps_task_and_maintenance_lease']=True
    b=client.submit('b',payload['prompt'],payload['model'])
    cancelled=client.cancel(ident)
    assert cancelled['cancel_requested'] and not cancelled['cleanup_complete']
    done=client.wait(ident,seconds=30,interval=.1)
    assert done['state']=='cancelled' and done['cleanup_complete'] and done['finished'] and idle('a'),done
    assert client.cancel(ident)['cleanup_complete']
    assert client.wait(b['id'],seconds=30,interval=.1)['result']['result']=='OK'
    wait(lambda:not broker.gate.status('A')['admitted_requests'])
    cases['cancel_by_ID_confirms_cleanup_repeat_cancel_safe_B_completes']=True
    # Kill the real CLI; final error remains retrievable, not a transport error.
    a=client.submit('a',payload['prompt'],payload['model']);pid=wait(lambda:cli_pids('a'))[0]
    docker('exec',containers['A'],'kill','-KILL',str(pid))
    done=client.wait(a['id'],seconds=30,interval=.1)
    assert done['state']=='failed' and done['cleanup_complete'] and idle('a'),done
    cases['crash_error_and_cleanup_are_retrievable']=True
    # Restart only the fictional A container; no auto-replay, then a new request succeeds.
    a=client.submit('a',payload['prompt'],payload['model']);wait(lambda:cli_pids('a'))
    docker('restart',containers['A'])
    done=client.wait(a['id'],seconds=30,interval=.1)
    assert done['state']=='interrupted' and done['cleanup_complete'],done
    wait(lambda:idle('a'))
    assert docker('exec',containers['A'],'sha256sum','/state/native-auth.json')==auth_hash
    assert docker('exec',containers['A'],'python3','-c',"from pathlib import Path;print(Path('/tmp/auth-observations.jsonl').exists())")=='False'
    cases['restart_is_interrupted_no_replay_credentials_unchanged']=True
    for account in ('a','b'):
        task=client.submit(account,payload['prompt'],payload['model'])
        done=client.wait(task['id'],seconds=30,interval=.1)
        assert done['state']=='succeeded' and done['cleanup_complete'] and done['result']['result']=='OK' and done['account']==account and done['container']==containers[account.upper()][:12]
        assert 'result' not in client.status(task['id']) and idle(account)
    cases['A_B_final_replies_correct_container_status_omits_body']=True
    docker('exec',containers['A'],'touch','/tmp/proxy-failed');time.sleep(.4)
    task=client.submit('a',payload['prompt']);done=client.wait(task['id'],seconds=30,interval=.1)
    assert done['state']=='failed' and done['cleanup_complete'] and idle('a'),done
    docker('exec',containers['A'],'rm','/tmp/proxy-failed')
    cases['admission_failure_reports_no_process_to_clean']=True
    try:client.status('0'*32);raise AssertionError('unknown id accepted')
    except APIError as e:assert e.status==404
    assert idle('a') and idle('b')
    cases['unknown_ID_404_no_remaining_CLI']=True
    report['passed']=True
