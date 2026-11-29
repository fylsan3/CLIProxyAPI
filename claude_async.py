"""Bounded asynchronous CLI receipts; no credentials, automatic replay or model retries."""
import copy,json,re,threading,time,uuid
from pathlib import Path
from claude_task_store import Store
from claude_code_control import command
from account_identity import valid_slug

ACTIVE={'starting','running','cleaning','unavailable'}
_FACTORY=threading.Lock()

class Tasks:
    TTL=86400
    LIMIT=128
    BYTE_LIMIT=32*1024*1024
    def __init__(self,broker):
        self.broker=broker;self.lock=threading.RLock();self.tasks={};self.stop=threading.Event();self.threads=[]
        self.store=Store(Path(broker.folder)/'claude-tasks.sqlite')
        try:
            for t in self.store.all():
                if not re.fullmatch(r'[0-9a-f]{32}',t['id']) or not valid_slug(t['account']) or not re.fullmatch(r'[0-9a-f]{64}',t['principal']):raise ValueError('task_record_invalid')
                self.tasks[t['id']]=t
            self.prune()
            # Reserve every unfinished account before serving any incoming request.
            for t in list(self.tasks.values()):
                if t['finished']:continue
                owner=t['owner'];lease=self.broker.gate.request(owner);lease.__enter__()
                self.spawn(t,owner,lease,None)
        except BaseException:
            self.close();raise
    def save(self,t):self.store.save(t['id'],t)
    def spawn(self,t,owner,lease,payload):
        thread=threading.Thread(target=self.run,args=(t,owner,lease,payload),daemon=True)
        self.threads.append(thread);thread.start()
    def close(self):
        self.stop.set()
        for thread in self.threads:
            if thread.ident is not None:thread.join(timeout=55)
        if any(thread.is_alive() for thread in self.threads):raise ValueError('task_observer_shutdown_pending')
        self.store.close()
    def prune(self):
        now=time.time()
        for ident,t in list(self.tasks.items()):
            if t['finished'] and now-t['finished']>self.TTL:
                self.store.delete(ident);del self.tasks[ident]
        total=sum(t.get('bytes',0) for t in self.tasks.values())
        for ident,t in list(self.tasks.items()):
            if len(self.tasks)<=self.LIMIT and total<=self.BYTE_LIMIT:break
            if t['finished']:
                total-=t.get('bytes',0);self.store.delete(ident);del self.tasks[ident]
    def view(self,t,include_result=True):
        data=copy.deepcopy(t['receipt'])
        if not include_result:data.pop('result',None)
        data['id']=t['id'];data['account']=t['account'];data['cancel_requested']=t['cancel']
        data['created_at']=t['created'];data['updated_at']=t['updated']
        data['finished']=bool(t['finished'])
        return data
    def update(self,t,**values):
        with self.lock:
            candidate=copy.deepcopy(t);candidate['receipt'].update(values);candidate['updated']=time.time()
            if values.get('cleanup_complete') and candidate['receipt']['state'] not in ACTIVE:
                candidate['finished']=time.time();candidate['bytes']=len(json.dumps(candidate['receipt'],ensure_ascii=False).encode())
                candidate['phase']='done'
            self.save(candidate) # Do not publish success or cleanup until committed.
            t.clear();t.update(candidate);self.prune()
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
            if self.stop.is_set():return 503,{'error':'controller_stopping'}
            self.prune()
            if len(self.tasks)>=self.LIMIT:
                oldest=next((ident for ident,t in self.tasks.items() if t['finished']),None)
                if oldest is not None:self.store.delete(oldest);del self.tasks[oldest]
                else:return 429,{'error':'task_capacity_reached'}
            if any(t['account']==account and not t['finished'] for t in self.tasks.values()):return 409,{'error':'claude_busy'}
            try:lease.__enter__()
            except ValueError:return 409,{'error':'account_maintenance'}
            ident=uuid.uuid4().hex;now=time.time()
            t={'phase':'prepared','baseline':None,'owner':owner,'id':ident,'principal':principal,'account':account,'created':now,'updated':now,'finished':None,'cancel':False,'receipt':{'state':'starting','cleanup_complete':False,'result':None,'error':None}}
            payload={k:body[k] for k in ('prompt','model') if k in body};payload['id']=ident
            try:
                self.save(t);self.tasks[ident]=t
                self.spawn(t,owner,lease,payload)
            except Exception:
                self.tasks.pop(ident,None);lease.__exit__(None,None,None);raise
            return 202,self.view(t)
    def run(self,t,owner,lease,payload):
        try:
            if payload is None and t['phase']=='prepared':
                self.update(t,state='cancelled' if t['cancel'] else 'interrupted',error='controller_restarted_before_dispatch',cleanup_complete=True);return
            if payload is not None:
                if self.stop.is_set():return
                if t['cancel']:
                    self.update(t,state='cancelled',cleanup_complete=True);return
                info=self.broker.inspect(owner)
                if not info or not info['State']['Running']:
                    self.update(t,state='failed',error='container_unavailable',cleanup_complete=True);return
                with self.lock:
                    if self.stop.is_set():return
                    candidate=copy.deepcopy(t);candidate['baseline']=[info['Id'],info['State'].get('StartedAt')];candidate['phase']='dispatching'
                    self.save(candidate);t.clear();t.update(candidate)
                # Only this original thread can submit; recovery NEVER submits.
                try:code,data=command(self.broker,t['account'],'job-start',payload)
                except Exception:code,data=503,{'error':'admission_status_unknown'}
                payload=None
                if code in (400,409):
                    self.update(t,state='failed',error=data.get('error'),cleanup_complete=True);return
            while not self.stop.is_set():
                try:
                    code,data=command(self.broker,t['account'],'job-cancel' if t['cancel'] else 'job-read',{'id':t['id']})
                    if self.stop.is_set():return
                    if code==200 and data.get('cleanup_complete') and data['state'] not in ACTIVE:
                        self.update(t,**{k:data[k] for k in ('state','result','exit_code','error','credential_revision','cleanup_complete','container') if k in data});return
                    info=self.broker.inspect(owner)
                    if info and t['baseline'] and (not info['State']['Running'] or [info['Id'],info['State'].get('StartedAt')]!=t['baseline']):
                        self.update(t,state='interrupted',error='container_restarted_or_stopped',cleanup_complete=True);return
                    if code==200:
                        self.update(t,**{k:data[k] for k in ('state','result','exit_code','error','credential_revision','cleanup_complete','container') if k in data})
                    else:self.update(t,state='unavailable',error=data.get('error','task_observation_unavailable'),cleanup_complete=False)
                except Exception:
                    try:self.update(t,state='unavailable',error='task_observation_or_storage_unavailable',cleanup_complete=False)
                    except Exception:pass # Retain last durable state; never release the lease.
                self.stop.wait(.5 if t['receipt']['state']!='unavailable' else 2)
        except Exception:
            try:self.update(t,state='unavailable',error='task_controller_or_storage_error',cleanup_complete=False)
            except Exception:pass
        finally:
            if t['finished'] or self.stop.is_set():lease.__exit__(None,None,None)
    def read(self,principal,ident,operation):
        if not re.fullmatch(r'[0-9a-f]{32}',ident):return 404,{'error':'task_not_found'}
        with self.lock:
            self.prune();t=self.tasks.get(ident)
            if not t or t['principal']!=principal:return 404,{'error':'task_not_found'}
            if operation=='cancel' and not t['finished']:
                candidate=copy.deepcopy(t);candidate['cancel']=True;candidate['updated']=time.time()
                self.save(candidate);t.clear();t.update(candidate)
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
