"""Disposable user-repository NewAPI against an already-authorized fake CPA."""
import http.client,json,os,pathlib,secrets,socket,subprocess,tempfile,time,urllib.request,uuid

def verify(cpa,root):
    path=root/'newapi';path.mkdir(mode=0o700)
    with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    unit='cpa-newapi-test-'+uuid.uuid4().hex[:12]
    command=['systemd-run','--quiet','--unit',unit,'--property=IPAddressDeny=any','--property=IPAddressAllow=localhost','--property=WorkingDirectory='+str(path),'--setenv=PORT='+str(port),'--setenv=SESSION_SECRET='+secrets.token_hex(32),'--setenv=SQLITE_PATH='+str(path/'test.db')+'?_pragma=busy_timeout(30000)&_pragma=journal_mode(WAL)&_txlock=immediate','/opt/newapi/releases/git-1db4b6e/new-api','--log-dir',str(path/'logs')]
    subprocess.run(command,check=True)
    headers={'Content-Type':'application/json'}
    def call(endpoint,body=None):
        request=urllib.request.Request('http://127.0.0.1:'+str(port)+endpoint,data=json.dumps(body).encode() if body is not None else None,headers=headers)
        with urllib.request.urlopen(request,timeout=30) as response:value=json.load(response)
        assert value.get('success'),(endpoint,value.get('message'))
        return value.get('data')
    try:
        for _ in range(100):
            try:
                call('/api/setup');break
            except OSError:time.sleep(.2)
        password='Fictional-test-admin-128!'
        # Fake model usage has no billable price; keep this exception confined
        # to this disposable test database, never the newly deployed instance.
        call('/api/setup',{'username':'admin','password':password,'confirmPassword':password,'SelfUseModeEnabled':True})
        login=call('/api/user/login',{'username':'admin','password':password});headers['Authorization']='Bearer '+login['access_token']
        call('/api/subscription-accounts/instances',{'name':'Fictional target','base_url':cpa.api.geturl(),'secret':cpa.key})
        call('/api/subscription-accounts/sync',{})
        overview=call('/api/subscription-accounts/')
        assert overview.get('accounts'),'newapi_did_not_receive_container_accounts'
        call('/api/channel/',{'mode':'single','channel':{'name':'Fictional CPA','type':14,'key':cpa.key,'base_url':cpa.api.geturl(),'models':'claude-opus-5-5','group':'default','status':1,'auto_ban':0}})
        call('/api/token/',{'name':'fictional','expired_time':-1,'unlimited_quota':True,'group':'default'})
        items=call('/api/token/');token=items['items'][0];key=call('/api/token/'+str(token['id'])+'/key',{})['key']
        headers['Authorization']='Bearer '+key
        c=http.client.HTTPConnection('127.0.0.1',port,timeout=60)
        c.request('POST','/v1/messages',json.dumps({'model':'claude-opus-5-5','max_tokens':16,'messages':[{'role':'user','content':'fictional NewAPI migration acceptance'}]}),headers)
        r=c.getresponse();body=r.read();c.close();assert r.status==200,(r.status,body[:500])
        value=json.loads(body);assert value.get('content')
        return {'management_sync':True,'account_count':len(overview['accounts']),'model_reply':True,'real_accounts_used':False,'production_newapi_changed':False}
    finally:
        subprocess.run(['systemctl','stop',unit],check=False,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        subprocess.run(['systemctl','reset-failed',unit],check=False,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
