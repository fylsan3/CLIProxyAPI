"""Candidate image acceptance on an internal Docker network; fictional A/B only."""
import base64, hashlib, json, subprocess, sys, tempfile, time, uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from broker import Broker,CLI,docker
from dashboard import action
from upgrade_accounts import migrate,rollback

def wait(fn):
    for _ in range(150):
        try:
            value=fn()
            if value:return value
        except (ValueError,OSError,subprocess.SubprocessError):pass
        time.sleep(.2)
    raise AssertionError('fixture_wait_timeout')

def close(b):
    b.stopping.set();b.packages.close();b.browsers.shutdown()
    b.protection.close();b.lease.close()
    if b.resources:b.resources.thread.join(10)

def run(old_root,authorize_file):
    # Surface fixture-only probe failures; production intentionally returns a safe error.
    import creation_probe
    creation_probe.PROBE_SCRIPT=creation_probe.PROBE_SCRIPT.replace('except Exception:', 'except Exception:\n    import traceback;traceback.print_exc(file=sys.stdout)')
    def probe(command,config,progress,timeout=30):
        result=subprocess.run(command,input=json.dumps(config),capture_output=True,text=True,timeout=timeout)
        assert result.returncode==0,('fixture_probe',result.stdout,result.stderr)
        frames=[json.loads(line) for line in result.stdout.splitlines()]
        return next(frame['location'] for frame in frames if 'location' in frame)
    creation_probe.discover=probe
    report={'real_accounts_used':False,'network':'internal-only','cases':{}}
    scope=uuid.uuid4().hex[:12];network='capture-release-'+scope
    images=json.loads((ROOT/'image.json').read_text());old=json.loads((old_root/'image.json').read_text())
    specs={o:{'proxy_port':1081+i,'origin_port':18081+i,'egress':'203.0.113.'+str(i+1),'timezone':tz} for i,(o,tz) in enumerate([('A','Asia/Tokyo'),('B','America/New_York')])}
    fixture=None;b=None;idents=set()
    with tempfile.TemporaryDirectory(prefix='capture-release-') as tmp:
        state=Path(tmp);private=state/'private';private.mkdir(mode=0o700)
        try:
            docker('network','create','--internal','--label','cpa.socks-lab='+scope,network)
            fixture=docker('run','-d','--pull=never','--network',network,'--read-only','--cap-drop','ALL','--tmpfs','/tmp:mode=1777','--tmpfs','/mock:mode=1777',images['tls_fixture'])
            ip=json.loads(docker('inspect',fixture))[0]['NetworkSettings']['Networks'][network]['IPAddress']
            f=private/'network-fixture.json';f.write_text(json.dumps({'mode':'closed_tls_test','scope':scope,'network':network,'ip':ip,'accounts':specs}));f.chmod(0o600)
            b=Broker(private);b.protection.control.image=old['tls_test']
            def ask(op,owner='A',**values):
                code,value=action(b,dict(action=op,slug=owner.lower(),**values));assert code in (200,202),(op,code,value);return value
            def card(owner):return json.loads((private/'environments'/(owner+'.json')).read_text())
            def call(owner,path,body=None,**kw):
                p=subprocess.run(CLI+['exec','--user','1001:1001','-i',card(owner)['container'],'/opt/native/worker','call'],input=json.dumps(dict(path=path,body=body or {},**kw))+'\n',capture_output=True,text=True,timeout=45,check=True)
                frames=[json.loads(x) for x in p.stdout.splitlines()];raw=b''.join(base64.b64decode(x['body']) for x in frames if 'body' in x)
                assert hashlib.sha256(raw).hexdigest()==frames[-1]['response_sha256']
                return frames[0]['status'],raw
            for owner in ('A','B'):
                b.admin('register',dict(slug=owner.lower(),label='Fictional '+owner,provider='claude-subscription'))
                b.admin('create',dict(slug=owner.lower(),proxy_url='socks5h://test-'+owner+':fixture-password-'+owner+'@'+ip+':'+str(specs[owner]['proxy_port'])))
                idents.add(card(owner)['environment_id'])
                code,raw=call(owner,'/auth/begin');assert code==200
                subprocess.run(CLI+['exec','--user','1001:1001','-i',card(owner)['container'],'python3','-B','-c',authorize_file.read_text()],input=json.dumps({'url':json.loads(raw)['authorization_url']}),text=True,capture_output=True,timeout=30,check=True)
                wait(lambda:json.loads(call(owner,'/health')[1]).get('authorized'))
                code,value=b.retry_backup(owner);assert code==200,value
                assert b.protection.state(owner)['backup_verified']
                print('Fictional '+owner+' ready on baseline image',flush=True)
            old_cards={o:card(o) for o in ('A','B')};close(b);b=None
            first=migrate(state,'A',private_folder=private)
            assert rollback(state,first['transaction'],private_folder=private)['rolled_back']
            wait(lambda:json.loads(call('A','/health')[1]).get('authorized'))
            for owner in ('A','B'):
                result=migrate(state,owner,private_folder=private)
                assert result['credentials_unchanged'] and result['environment_preserved']
                assert card(owner)['hostname']==old_cards[owner]['container'][:12]
                assert json.loads(call(owner,'/health')[1])['capture_audit']['count_control_version']==1
            report['cases']['linux_private_folder_upgrade_and_rollback']=True
            report['cases']['A_B_credentials_environment_hostname_preserved']=True
            b=Broker(private)
            ask('capture-set',enabled=True,request_limit=2)
            assert not ask('capture-list','B',offset=0)['window']['active']
            def message(owner):
                code,raw=call(owner,'/v1/messages',{'model':'claude-sonnet-4-6','max_tokens':16,'messages':[{'role':'user','content':'ordinary'}]},model='claude-sonnet-4-6',source_format='claude',response_format='claude')
                assert code==200,(code,raw[:300]);return raw
            message('A');message('B')
            observed=ask('capture-list',offset=0);assert observed['window']['claimed']==1,observed
            docker('restart',card('A')['container']);wait(lambda:json.loads(call('A','/health')[1]).get('authorized'))
            assert ask('capture-list',offset=0)['window']['claimed']==1
            message('A');observed=ask('capture-list',offset=0)
            assert observed['window']['claimed']==2 and not observed['window']['active'],observed
            ids={x['sample_id'] for x in observed['samples']};assert len(ids)==2,observed
            message('A');assert {x['sample_id'] for x in ask('capture-list',offset=0)['samples']}==ids
            sid=next(iter(ids));prep=ask('capture-raw-prepare',sample_id=sid);offset=0;parts=[]
            while offset is not None:
                part=ask('capture-raw-read',sample_id=sid,offset=offset,sha256=prep['sha256']);parts.append(base64.b64decode(part['data']));offset=part['next_offset']
            data=b''.join(parts);assert hashlib.sha256(data).hexdigest()==prep['sha256'];sample=json.loads(data)
            assert sample['redacted'] is False and sample['source']=='captured_original'
            for kind in ('request','response'):
                body=sample[kind]['body'];assert hashlib.sha256(base64.b64decode(body['base64'])).hexdigest()==body['sha256']
            assert sample['request']['metadata']['before_override']['headers']
            assert sample['request']['metadata']['wire_headers']
            code,_=action(b,dict(action='capture-raw-read',slug='b',sample_id=sid,offset=0,sha256=prep['sha256']));assert code==409
            assert not ask('capture-list','B',offset=0)['samples']
            ask('capture-set',enabled=True,request_limit=2);ask('capture-set',enabled=False,request_limit=2)
            assert not ask('capture-list',offset=0)['window']['active']
            report['cases'].update(actual_worker_count_stop=True,count_survives_container_restart=True,post_limit_not_captured=True,A_B_isolated=True,raw_download_preserves_headers_and_body_bytes=True,manual_stop=True)
            print(json.dumps(report),flush=True)
            (ROOT/'evidence/capture-linux-release-acceptance.json').write_text(json.dumps(report,indent=2)+'\n')
        finally:
            if b:close(b)
            for p in (private/'environments').glob('*.json'):
                value=json.loads(p.read_text())
                if value.get('environment_id'):idents.add(value['environment_id'])
            for ident in idents:
                for listing,remove in [(['ps','-a'],['rm','-f']),(['volume','ls'],['volume','rm'])]:
                    ids=docker(*listing,'--filter','label=cpa.retention.id='+ident,'-q').split()
                    if ids:docker(*remove,*ids,timeout=60)
            if fixture:docker('rm','-f',fixture)
            docker('network','rm',network)

if __name__=='__main__':run(Path(sys.argv[1]),Path(sys.argv[2]))
