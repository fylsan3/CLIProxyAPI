"""SIGKILL/restart the controller process; retain actual CLI jobs in fake A/B containers."""
import json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'examples'))
from claude_code_async_client import ClaudeTasksClient
from claude_code_client import APIError

def run(containers,port,key,key2,report,docker,wait,cli_pids,idle,folder,restart,get_controller):
    client=ClaudeTasksClient('http://127.0.0.1:'+str(port),key);other=ClaudeTasksClient('http://127.0.0.1:'+str(port),key2)
    cases=report['cases'];model='claude-sonnet-4-6'
    def submit(account):return client.submit(account,'Please only reply OK',model)['id']
    def count(account):
        return int(docker('exec',containers[account.upper()],'python3','-c',"from pathlib import Path;p=Path('/state/mock-model-events.jsonl');print(len(p.read_text().splitlines()) if p.exists() else 0)"))
    def delay(account,value):docker('exec',containers[account.upper()],'sh','-c','echo '+str(value)+' > /tmp/model-delay')
    def kill():p=get_controller();p.kill();p.wait(timeout=10)
    hashes={x:docker('exec',containers[x],'sha256sum','/state/native-auth.json') for x in ('A','B')}
    # A and B keep executing while the process holding the HTTP/SQLite index dies.
    delay('a',20);delay('b',20)
    a=submit('a');b=submit('b');wait(lambda:count('a')==1 and count('b')==1)
    restart()
    assert client.status(a)['id']==a and client.status(b)['id']==b
    assert not client.status(a)['cleanup_complete']
    try:other.result(a);raise AssertionError('other key accessed recovered task')
    except APIError as e:assert e.status==404
    client.cancel(a);done=client.wait(a,seconds=30,interval=.2)
    assert done['state']=='cancelled' and done['cleanup_complete'] and idle('a')
    assert client.wait(b,seconds=35,interval=.2)['result']['result']=='OK'
    assert count('a')==1 and count('b')==1
    cases['running_A_B_SIGKILL_restart_original_ID_cancel_no_replay']=True
    cases['restored_task_API_key_isolation']=True
    saved=client.result(b)['result'];restart();assert client.result(b)['result']==saved
    cases['completed_reply_exact_after_repeated_restart']=True
    # Finish while controller is dead, then restart the container too: retrieve its durable receipt.
    delay('a',3);a=submit('a');wait(lambda:count('a')==2);kill();wait(lambda:idle('a'))
    docker('restart',containers['A']);wait(lambda:idle('a'));restart()
    done=client.wait(a,seconds=30,interval=.2)
    assert done['state']=='succeeded' and done['result']['result']=='OK' and count('a')==2,done
    cases['reply_finished_offline_survives_worker_and_controller_restart']=True
    # Commit cancellation while control calls are unavailable, then crash before delivery.
    delay('a',20);a=submit('a');wait(lambda:count('a')==3)
    (folder/'control-offline').touch()
    wait(lambda:client.status(a)['state']=='unavailable')
    acknowledgement=client.cancel(a);assert acknowledgement['cancel_requested'] and not acknowledgement['cleanup_complete']
    kill();(folder/'control-offline').unlink();restart()
    done=client.wait(a,seconds=30,interval=.2)
    assert done['state']=='cancelled' and done['cleanup_complete'] and count('a')==3
    cases['cancel_persisted_before_delivery_survives_SIGKILL']=True
    # Missing receipt is NOT proof of termination. Preserve unknown across restart.
    a=submit('a');wait(lambda:count('a')==4);(folder/'control-missing').touch();restart()
    wait(lambda:client.status(a)['state']=='unavailable')
    v=client.status(a);assert not v['finished'] and not v['cleanup_complete'] and cli_pids('a')
    client.cancel(a);assert not client.status(a)['cleanup_complete']
    (folder/'control-missing').unlink();done=client.wait(a,seconds=30,interval=.2)
    assert done['state']=='cancelled' and done['cleanup_complete'] and count('a')==4
    cases['missing_receipt_unknown_never_claims_cleanup_or_replays']=True
    # Both ends restart mid-flight; there is proof old container processes ended.
    a=submit('a');wait(lambda:count('a')==5);kill();docker('restart',containers['A']);wait(lambda:idle('a'));restart()
    done=client.wait(a,seconds=30,interval=.2)
    assert done['state']=='interrupted' and done['cleanup_complete'] and count('a')==5,done
    cases['both_restart_inflight_interrupted_without_replay']=True
    for x in ('A','B'):assert docker('exec',containers[x],'sha256sum','/state/native-auth.json')==hashes[x]
    assert idle('a') and idle('b')
    cases['A_B_credentials_unchanged_no_remaining_CLI']=True
    report['passed']=True
