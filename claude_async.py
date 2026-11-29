"""Bounded asynchronous CLI receipts; no credentials, automatic replay or model retries."""
import copy,json,re,threading,time,uuid
from claude_code_control import command
from account_identity import valid_slug

ACTIVE={'starting','running','cleaning','unavailable'}
_FACTORY=threading.Lock()

class Tasks:
    TTL=86400
    LIMIT=128
    BYTE_LIMIT=32*1024*1024
    def __init__(self,broker):
        self.broker=broker;self.lock=threading.RLock();self.tasks={}
    def prune(self):
        now=time.time()
        for ident,t in list(self.tasks.items()):
            if t['finished'] and now-t['finished']>self.TTL:del self.tasks[ident]
        total=sum(t.get('bytes',0) for t in self.tasks.values())
        for ident,t in list(self.tasks.items()):
            if len(self.tasks)<=self.LIMIT and total<=self.BYTE_LIMIT:break
            if t['finished']:
                total-=t.get('bytes',0);del self.tasks[ident]
    def view(self,t,include_result=True):
        data=copy.deepcopy(t['receipt'])
        if not include_result:data.pop('result',None)
        data['id']=t['id'];data['account']=t['account'];data['cancel_requested']=t['cancel']
        data['created_at']=t['created'];data['updated_at']=t['updated']
        data['finished']=bool(t['finished'])
        return data
    def update(self,t,**values):
        with self.lock:
            t['receipt'].update(values);t['updated']=time.time()
            if values.get('cleanup_complete') and t['receipt']['state'] not in ACTIVE:
                t['finished']=time.time();t['bytes']=len(json.dumps(t['receipt'],ensure_ascii=False).encode());self.prune()
    def create(self,principal,body):
        if not isinstance(body,dict) or set(body)-{'account','prompt','model'}:return 400,{'error':'invalid_claude_request'}
        account=body.get('account');prompt=body.get('prompt');model=body.get('model')
        if not valid_slug(account):return 400,{'error':'invalid_account'}
        if not isinstance(prompt,str) or not prompt.strip() or len(prompt.encode())>65536:return 400,{'error':'invalid_prompt'}
        if model is not None and (not isinstance(model,str) or not re.fullmatch(r'[A-Za-z0-9._:-]{1,128}',model)):return 400,{'error':'invalid_model'}
        try:owner=self.broker.registry.get(account)['owner']
        except ValueError:return 400,{'error':'account_not_registered'}
        lease=self.broker.gate.request(owner)
        with self.lock:
            self.prune()
            if len(self.tasks)>=self.LIMIT:
                oldest=next((ident for ident,t in self.tasks.items() if t['finished']),None)
                if oldest is not None:del self.tasks[oldest]
                else:return 429,{'error':'task_capacity_reached'}
            if any(t['account']==account and not t['finished'] for t in self.tasks.values()):return 409,{'error':'claude_busy'}
            try:lease.__enter__()
            except ValueError:return 409,{'error':'account_maintenance'}
            ident=uuid.uuid4().hex;now=time.time()
            t={'id':ident,'principal':principal,'account':account,'created':now,'updated':now,'finished':None,'cancel':False,'receipt':{'state':'starting','cleanup_complete':False,'result':None,'error':None}}
            self.tasks[ident]=t
            payload={k:body[k] for k in ('prompt','model') if k in body};payload['id']=ident
            thread=threading.Thread(target=self.run,args=(t,owner,lease,payload),daemon=True)
            try:thread.start()
            except Exception:
                del self.tasks[ident];lease.__exit__(None,None,None);raise
            return 202,self.view(t)
    def run(self,t,owner,lease,payload):
        baseline=None;admitted=False
        try:
            with self.lock:
                cancelled=t['cancel']
            if cancelled:
                self.update(t,state='cancelled',cleanup_complete=True);return
            info=self.broker.inspect(owner)
            if not info or not info['State']['Running']:
                self.update(t,state='failed',error='container_unavailable',cleanup_complete=True);return
            baseline=(info['Id'],info['State'].get('StartedAt'))
            try:code,data=command(self.broker,t['account'],'job-start',payload)
            except Exception:code,data=503,{'error':'admission_status_unknown'}
            # Validation/busy errors prove no admission. Transport errors do not.
            if code in (400,409):
                self.update(t,state='failed',error=data.get('error'),cleanup_complete=True);return
            admitted=True
            while True:
                try:
                    code,data=command(self.broker,t['account'],'job-cancel' if t['cancel'] else 'job-read',{'id':t['id']})
                    if code==200:
                        values={k:data[k] for k in ('state','result','exit_code','error','credential_revision','cleanup_complete','container') if k in data}
                        self.update(t,**values)
                        if data.get('cleanup_complete') and data['state'] not in ACTIVE:return
                    else:
                        info=self.broker.inspect(owner)
                        # A stopped/restarted/replaced container cannot retain that process.
                        if info and (not info['State']['Running'] or (info['Id'],info['State'].get('StartedAt'))!=baseline):
                            self.update(t,state='interrupted',error='container_restarted_or_stopped',cleanup_complete=True);return
                        self.update(t,state='unavailable',error=data.get('error','task_observation_unavailable'),cleanup_complete=False)
                except Exception:self.update(t,state='unavailable',error='task_observation_unavailable',cleanup_complete=False)
                time.sleep(.5 if t['receipt']['state']!='unavailable' else 2)
        except Exception:
            self.update(t,state='unavailable' if admitted else 'failed',error='task_controller_error',cleanup_complete=not admitted)
        finally:
            # If ownership/cleanup is uncertain, keep maintenance blocked.
            if t['finished']:lease.__exit__(None,None,None)
    def read(self,principal,ident,operation):
        if not re.fullmatch(r'[0-9a-f]{32}',ident):return 404,{'error':'task_not_found'}
        with self.lock:
            self.prune();t=self.tasks.get(ident)
            if not t or t['principal']!=principal:return 404,{'error':'task_not_found'}
            if operation=='cancel' and not t['finished']:
                t['cancel']=True;t['updated']=time.time()
            code=202 if operation in ('cancel','result') and not t['finished'] else 200
            return code,self.view(t,include_result=operation=='result')

def handle(broker,body):
    if not isinstance(body,dict) or set(body)!={'principal','operation','id','payload'}:return 400,{'error':'invalid_task_request'}
    principal=body['principal']
    if not isinstance(principal,str) or not re.fullmatch(r'[0-9a-f]{64}',principal):return 401,{'error':'authentication_required'}
    with _FACTORY:
        if not hasattr(broker,'claude_tasks'):broker.claude_tasks=Tasks(broker)
    manager=broker.claude_tasks
    if body['operation']=='create':return manager.create(principal,body['payload'])
    if body['operation'] not in ('status','result','cancel'):return 400,{'error':'invalid_task_operation'}
    return manager.read(principal,body['id'],body['operation'])
