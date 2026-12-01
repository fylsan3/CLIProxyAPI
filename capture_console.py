"""Authenticated per-account capture controls. No provider or browser requests.

Preview stays sanitized. Explicit original downloads retain captured fields and
body bytes; raw exports use bounded temporary memory, never the preview cache.
Archive encryption keys stay in the account volume.
"""
import base64, hashlib, json, os, re, subprocess, tempfile, threading, time
from pathlib import Path
from account_identity import owner_for
from host_runtime import docker_cli
from storage_guard import private_directory, private_file
from sample_status import response_review

MAX_EXPORT = 16 * 1024 * 1024
CHUNK = 64 * 1024
SAMPLE = re.compile(r'[0-9a-f]{24}-[0-9a-f]{4}')
# This fixed program runs as the account-volume owner; the caller supplies data,
# never a path, command, executable or upstream URL.
PROGRAM = r'''
import base64,fcntl,hashlib,hmac,json,os,re,shutil,stat,sys,tempfile,time
from pathlib import Path
v=json.load(sys.stdin);root=Path('/state');window=root/'capture-window.json'
def regular(p):
 i=p.lstat()
 if not stat.S_ISREG(i.st_mode) or i.st_uid!=os.getuid() or i.st_nlink!=1 or i.st_mode & 0o077:raise ValueError('unsafe')
 return p
def directory(p):
 i=p.lstat()
 if not stat.S_ISDIR(i.st_mode) or p.is_symlink() or i.st_uid!=os.getuid():raise ValueError('unsafe')
 return p
def read_window():
 if not window.exists() and not window.is_symlink():return {'enabled':False,'expires':0,'active':False,'claimed':0}
 d=json.loads(regular(window).read_text());expires=d.get('expires',0)
 if type(d.get('enabled')) is not bool or type(expires) is not int:raise ValueError('unsafe')
 if d.get('mode')=='count':
  limit=d.get('request_limit');claimed=d.get('claimed')
  if type(limit) is not int or not 1<=limit<=1000 or type(claimed) is not int or not 0<=claimed<=limit or not re.fullmatch('[0-9a-f]{24}',d.get('session_id','')):raise ValueError('unsafe')
  d['active']=d['enabled'] and claimed<limit
 else:d['active']=d['enabled'] and expires>time.time()
 return d
try:
 directory(root)
 if v['op']=='set':
  if type(v['enabled']) is not bool or type(v['request_limit']) is not int or not 1<=v['request_limit']<=1000:raise ValueError('invalid')
  lockpath=root/'capture-window.lock'
  fd=os.open(lockpath,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
  with os.fdopen(fd,'r+') as lock:
   regular(lockpath);fcntl.flock(lock.fileno(),fcntl.LOCK_EX)
   d=read_window()
   if v['enabled']:
    if d.get('active'):raise ValueError('already_active')
    d={'enabled':True,'expires':0,'mode':'count','request_limit':v['request_limit'],'claimed':0,'session_id':os.urandom(12).hex()}
   else:d.update(enabled=False,stop_reason='manual')
   d.pop('active',None)
   fd,name=tempfile.mkstemp(prefix='.capture-window-',dir=root)
   try:
    with os.fdopen(fd,'w') as f:os.fchmod(f.fileno(),0o600);json.dump(d,f);f.flush();os.fsync(f.fileno())
    os.replace(name,window)
    fd=os.open(root,os.O_RDONLY);os.fsync(fd);os.close(fd)
   finally:
    if os.path.exists(name):os.unlink(name)
  out={'window':read_window(),'observed_at':int(time.time())}
 elif v['op']=='prune':
  # The broker holds the account maintenance gate and has verified the worker idle.
  fd=os.open(root/'capture-window.lock',os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
  with os.fdopen(fd,'r+') as lock:
   regular(root/'capture-window.lock');fcntl.flock(lock.fileno(),fcntl.LOCK_EX)
   if read_window().get('active'):raise ValueError('capture_cleanup_active')
   base=root/'http-samples';folders={};rows=[];files_checked=0
   if base.exists() or base.is_symlink():
    directory(base)
    for folder in base.iterdir():
     if not re.fullmatch('[0-9a-f]{24}',folder.name):raise ValueError('capture_cleanup_unsafe')
     directory(folder);stamp=folder.stat().st_mtime;folders[folder]=[]
     if len(folders)>10000:raise ValueError('capture_cleanup_too_large')
     # Validate the entire deletion scope before deleting anything; never follow links.
     for parent,dirs,files in os.walk(folder,followlinks=False):
      for name in dirs:directory(Path(parent)/name)
      for name in files:regular(Path(parent)/name)
      files_checked+=len(dirs)+len(files)
      if files_checked>100000:raise ValueError('capture_cleanup_too_large')
     for entry in folder.iterdir():
      if entry.is_dir():
       if not re.fullmatch('[0-9a-f]{4}',entry.name):raise ValueError('capture_cleanup_unsafe')
       rows.append((stamp,folder.name+'-'+entry.name,entry));folders[folder].append(entry)
    rows.sort(reverse=True);keep=rows[0] if rows else None;deleted=0
    for folder,entries in folders.items():
     if keep and folder==keep[2].parent:
      for entry in entries:
       if entry!=keep[2]:shutil.rmtree(entry);deleted+=1
     else:
      shutil.rmtree(folder);deleted+=len(entries)
   else:keep=None;deleted=0
  out={'deleted':deleted,'retained':1 if keep else 0,'kept_sample_id':keep[1] if keep else None,'window':read_window(),'observed_at':int(time.time())}
 elif v['op']=='list':
  base=root/'http-samples';rows=[];truncated=False
  if base.exists():
   directory(base)
   # Bound work and output even when a host has accumulated a long history.
   folders=[]
   with os.scandir(base) as entries:
    for entry in entries:
     if re.fullmatch('[0-9a-f]{24}',entry.name) and entry.is_dir(follow_symlinks=False):
      folders.append((entry.stat(follow_symlinks=False).st_mtime,entry.name))
      if len(folders)>10000:raise ValueError('history_too_large')
   folders.sort(reverse=True);truncated=len(folders)>500
   for stamp,name in folders[:500]:
    folder=directory(base/name)
    for entry in folder.iterdir():
     if re.fullmatch('[0-9a-f]{4}',entry.name) and entry.is_dir() and not entry.is_symlink():
      rows.append({'sample_id':name+'-'+entry.name,'created_at':stamp,
       'sealed_files_present':all((entry/f).is_file() and not (entry/f).is_symlink() for f in ('request.json.enc','response.json.enc','request.bin.enc','response.bin.enc'))})
      if len(rows)>=1000:truncated=True;break
    if len(rows)>=1000:break
  rows.sort(key=lambda x:(x['created_at'],x['sample_id']),reverse=True)
  offset=v['offset'];out={'window':read_window(),'observed_at':int(time.time()),'samples':rows[offset:offset+25],
   'next_offset':offset+25 if len(rows)>offset+25 else None,'history_limited':truncated}
 elif v['op'] in ('export','export-original','export-bodies'):
  if not re.fullmatch('[0-9a-f]{24}-[0-9a-f]{4}',v['sample_id']):raise ValueError('invalid')
  archive,exchange=v['sample_id'].split('-');base=directory(root/'http-samples');folder=directory(directory(base/archive)/exchange)
  sys.path.insert(0,'/opt/native');import sample_export,http_archive
  key=http_archive.private_file(root/'http-capture.key')
  if v['op']=='export':
   sanitizer=sample_export.Sanitizer(hmac.new(key,b'sanitized-fixture-v1',hashlib.sha256).digest())
   out=sanitizer.exchange(folder,key)
  elif v['op']=='export-bodies':
   import gzip,io,zlib
   q,r,body,reply=http_archive.load_exchange(folder,key,allow_incomplete=True)
   def readable(raw,meta):
    limit=4*1024*1024
    encoding=','.join(str(x) for k,values in meta.get('headers',{}).items() if k.lower()=='content-encoding' for x in values).lower()
    result={'encoded_bytes':len(raw),'encoded_sha256':hashlib.sha256(raw).hexdigest(),'content_encoding':encoding or 'identity','complete':bool(meta.get('complete'))}
    try:
     if not raw:return dict(result,available=True,format='empty',text='',decoded_bytes=0)
     if len(raw)>limit:raise ValueError('body_preview_too_large')
     for method in reversed([x.strip() for x in encoding.split(',') if x.strip()]):
      if method=='identity':continue
      if method=='gzip':
       with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:raw=f.read(limit+1)
      elif method=='deflate':
       try:
        d=zlib.decompressobj();decoded=d.decompress(raw,limit+1)
       except zlib.error:
        d=zlib.decompressobj(-zlib.MAX_WBITS);decoded=d.decompress(raw,limit+1)
       if len(decoded)>limit:raise ValueError('body_preview_too_large')
       if not d.eof or d.unused_data:raise ValueError('body_decode_failed')
       raw=decoded
      elif method=='br':raw=sample_export.decode_brotli(raw,limit=limit)
      elif method=='zstd':
       try:import zstandard
       except ImportError:raise ValueError('body_encoding_unavailable') from None
       with zstandard.ZstdDecompressor().stream_reader(io.BytesIO(raw)) as f:raw=f.read(limit+1)
      else:raise ValueError('body_encoding_unsupported')
      if len(raw)>limit:raise ValueError('body_preview_too_large')
     value=raw.decode('utf-8');kind='text'
     try:json.loads(value);kind='json'
     except ValueError:
      if value.lstrip().startswith(('event:','data:',':')):kind='sse'
     return dict(result,available=True,format=kind,text=value,decoded_bytes=len(raw))
    except UnicodeDecodeError:return dict(result,available=False,reason='body_not_utf8')
    except Exception as error:
     reason=str(error);allowed={'body_preview_too_large','body_encoding_unavailable','body_encoding_unsupported','decoded_body_too_large'}
     if reason=='brotli_decoder_unavailable':reason='body_encoding_unavailable'
     return dict(result,available=False,reason=reason if reason in allowed else 'body_decode_failed')
   out={'schema':1,'source':'captured_original_bodies','redacted':False,'sample_id':v['sample_id'],'request':readable(body,q),'response':readable(reply,r)}
  else:
   q,r,body,reply=http_archive.load_exchange(folder,key,allow_incomplete=True)
   def payload(raw):
    result={'base64':base64.b64encode(raw).decode(),'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}
    try:result['utf8']=raw.decode('utf-8')
    except UnicodeDecodeError:pass
    return result
   import field_provenance
   stages={}
   for name,path,stage in [('worker_ingress',folder.parent/'ingress.json.enc','worker_ingress'),('native_prepared',folder/'native-request.json.enc','native_prepared')]:
    stages[name]=field_provenance.snapshot(path,key,archive,stage)[0] if path.exists() or path.is_symlink() else None
   returned=folder.parent/'worker-return.json.enc'
   stages['worker_return']=json.loads(http_archive.decrypt(returned,key)) if returned.exists() or returned.is_symlink() else None
   if stages['worker_return'] is not None and stages['worker_return'].get('archive_id')!=archive:raise ValueError('return_binding_mismatch')
   out={'schema':1,'source':'captured_original','redacted':False,'sample_id':v['sample_id'],
    'request':{'metadata':q,'body':payload(body)},'response':{'metadata':r,'body':payload(reply)},'stages':stages,
    'completeness':{'request':bool(q.get('complete')),'response':bool(r.get('complete'))},
    'body_encoding':'base64 preserves recorded bytes; utf8 is an optional readable view',
    'tls_packets_preserved':False,'missing_stages':'null means not recorded or not finalized'}
 else:raise ValueError('invalid')
 encoded=json.dumps(out,ensure_ascii=False)
 if len(encoded.encode())>16*1024*1024:raise ValueError('export_too_large')
 print(encoded)
except Exception as error:
 reason=str(error)
 if reason=='unsafe' and v.get('op')=='prune':reason='capture_cleanup_unsafe'
 allowed={'capture_cleanup_active','capture_cleanup_unsafe','capture_cleanup_too_large'}
 print(json.dumps({'error':reason if reason in allowed else 'capture_export_too_large' if reason=='export_too_large' else 'capture_operation_failed'}));sys.exit(1)
'''

def execute(container, payload):
    with tempfile.TemporaryFile() as output:
        # The fixed program bounds its serialized output before writing stdout.
        code='import resource;resource.setrlimit(resource.RLIMIT_FSIZE,('+str(MAX_EXPORT)+','+str(MAX_EXPORT)+'))\n'+PROGRAM
        try:
            p=subprocess.run(docker_cli()+['exec','--user','1001:1001','-i',container,'timeout','--signal=TERM','--kill-after=2s','40s','python3','-B','-c',code],
                             input=json.dumps(payload).encode(),stdout=output,stderr=subprocess.DEVNULL,timeout=45)
        except (OSError,subprocess.TimeoutExpired):raise ValueError('capture_container_unavailable') from None
        size=output.tell()
        if size>=MAX_EXPORT:raise ValueError('capture_export_too_large')
        if p.returncode:
            output.seek(0)
            try:message=json.load(output).get('error')
            except (ValueError,AttributeError):message=None
            allowed={'capture_export_too_large','capture_cleanup_active','capture_cleanup_unsafe','capture_cleanup_too_large'}
            raise ValueError(message if message in allowed else 'capture_not_ready_or_unreadable')
        output.seek(0)
        return json.load(output)

class CaptureConsole:
    def __init__(self,broker,runner=execute,clock=time.time):
        self.broker=broker;self.runner=runner;self.clock=clock
        self.root=broker.folder/'capture-console';private_directory(self.root)
        self.mutex=threading.Lock();self.locks={}
        self.raw_mutex=threading.Lock();self.raw_exports={}
    def lock(self,owner):
        with self.mutex:return self.locks.setdefault(owner,threading.Lock())
    def prepare_original(self,owner,scope,sample_id):
        value=self.call(owner,{'op':'export-original','sample_id':sample_id})
        if value.get('source')!='captured_original' or value.get('redacted') is not False or value.get('sample_id')!=sample_id:raise ValueError('capture_invalid_sample')
        return self.cache_original(scope,sample_id,value)
    def prepare_bodies(self,owner,scope,sample_id):
        value=self.call(owner,{'op':'export-bodies','sample_id':sample_id})
        if value.get('source')!='captured_original_bodies' or value.get('redacted') is not False or value.get('sample_id')!=sample_id:raise ValueError('capture_invalid_sample')
        return self.cache_original(scope,sample_id,value,'bodies')
    def cache_original(self,scope,sample_id,value,kind='raw'):
        raw=json.dumps(value,ensure_ascii=False,indent=2).encode()
        if len(raw)>MAX_EXPORT:raise ValueError('capture_export_too_large')
        digest=hashlib.sha256(raw).hexdigest();key=(scope,sample_id,kind);expires=self.clock()+300
        token=object();entry={'raw':raw,'sha256':digest,'expires':expires,'token':token}
        with self.raw_mutex:
            for k,v in list(self.raw_exports.items()):
                if v['expires']<=self.clock():
                    v['timer'].cancel();del self.raw_exports[k]
            if key not in self.raw_exports and len(self.raw_exports)>=4:raise ValueError('capture_download_busy')
            previous=self.raw_exports.get(key)
            if previous:previous['timer'].cancel()
            def expire():
                with self.raw_mutex:
                    current=self.raw_exports.get(key)
                    if current and current['token'] is token:del self.raw_exports[key]
            timer=threading.Timer(300,expire);timer.daemon=True;entry['timer']=timer
            self.raw_exports[key]=entry;timer.start()
        return {'sample_id':sample_id,'bytes':len(raw),'sha256':digest,'chunk_bytes':CHUNK,'expires':expires}
    def read_original(self,scope,body,kind='raw'):
        with self.raw_mutex:
            key=(scope,body['sample_id'],kind);entry=self.raw_exports.get(key)
            if not entry or entry['expires']<=self.clock():
                self.raw_exports.pop(key,None);raise ValueError('capture_download_expired')
            if entry['sha256']!=body['sha256']:raise ValueError('capture_sample_changed')
            raw=entry['raw'];offset=body['offset'];size=len(raw)
            if offset>size:raise ValueError('capture_invalid_request')
            chunk=raw[offset:offset+CHUNK]
            return {'sample_id':body['sample_id'],'offset':offset,'total':size,'sha256':entry['sha256'],
                    'data':base64.b64encode(chunk).decode(),'next_offset':offset+CHUNK if offset+CHUNK<size else None}
    def binding(self,slug):
        self.broker.registry.get(slug);owner=owner_for(slug)
        card=self.broker.protection.control.load(owner)
        env=card.get('environment_id')
        if not isinstance(env,str) or not env:raise ValueError('capture_environment_missing')
        return owner,card,hashlib.sha256((owner+'\0'+env).encode()).hexdigest()
    def folder(self,scope):
        path=self.root/scope;private_directory(path);return path
    def atomic(self,path,data):
        private_file(path);fd,name=tempfile.mkstemp(dir=path.parent,prefix='.capture-')
        try:
            with os.fdopen(fd,'wb') as f:os.fchmod(f.fileno(),0o600);f.write(data);f.flush();os.fsync(f.fileno())
            os.replace(name,path)
        finally:
            if os.path.exists(name):os.unlink(name)
    def call(self,owner,payload):
        info=self.broker.inspect(owner)
        if not info or info['State']['Status']!='running':raise ValueError('capture_container_unavailable')
        return self.runner(info['Id'],payload)
    def clear_exports(self,scope):
        with self.raw_mutex:
            for key,entry in list(self.raw_exports.items()):
                if key[0]==scope:entry['timer'].cancel();del self.raw_exports[key]
        for path in self.folder(scope).iterdir():
            if re.fullmatch(r'[0-9a-f]{24}-[0-9a-f]{4}(?:\.meta)?\.json',path.name):
                private_file(path);path.unlink(missing_ok=True)
    def action(self,body):
        schemas={'capture-list':{'action','slug','offset'},'capture-set':{'action','slug','enabled','request_limit'},
                 'capture-prepare':{'action','slug','sample_id'},'capture-read':{'action','slug','sample_id','offset','sha256'}}
        schemas['capture-raw-prepare']=schemas['capture-prepare']
        schemas['capture-raw-read']=schemas['capture-read']
        schemas['capture-body-prepare']=schemas['capture-prepare']
        schemas['capture-body-read']=schemas['capture-read']
        schemas['capture-prune']={'action','slug','confirm','keep_latest'}
        op=body.get('action')
        if op not in schemas or set(body)!=schemas[op]:return 400,{'error':'capture_invalid_request'}
        try:
            owner,card,scope=self.binding(body['slug'])
            if op=='capture-prune' and (body['confirm'] is not True or type(body['keep_latest']) is not int or body['keep_latest']!=1):raise ValueError('capture_invalid_request')
            if op in ('capture-prepare','capture-read','capture-raw-prepare','capture-raw-read','capture-body-prepare','capture-body-read') and (not isinstance(body['sample_id'],str) or not SAMPLE.fullmatch(body['sample_id'])):raise ValueError('capture_invalid_request')
            if op in ('capture-list','capture-read','capture-raw-read','capture-body-read') and (type(body['offset']) is not int or not 0<=body['offset']<=MAX_EXPORT):raise ValueError('capture_invalid_request')
            if op=='capture-list' and body['offset']>1000:raise ValueError('capture_invalid_request')
            if op=='capture-set' and (type(body['enabled']) is not bool or type(body['request_limit']) is not int or not 1<=body['request_limit']<=1000):raise ValueError('capture_invalid_request')
            if op in ('capture-read','capture-raw-read','capture-body-read') and (not isinstance(body['sha256'],str) or not re.fullmatch('[0-9a-f]{64}',body['sha256'])):raise ValueError('capture_invalid_request')
            lock=self.lock(owner)
            if not lock.acquire(blocking=False):return 409,{'error':'capture_busy'}
            try:
                gate=self.broker.gate.maintenance if op=='capture-prune' else self.broker.gate.request
                with gate(owner):
                    # Bind every request to the current environment; no cross-account cache.
                    if self.binding(body['slug'])[2]!=scope:raise ValueError('capture_environment_changed')
                    folder=self.folder(scope)
                    if op=='capture-prune':
                        status,health=self.broker.invoke(owner,'/health',{})
                        flags=('refreshing','account_updating','authorization_pending')
                        if status!=200 or type(health.get('active_calls')) is not int or any(type(health.get(k)) is not bool for k in flags):raise ValueError('capture_cleanup_state_unknown')
                        if health['active_calls'] or any(health[k] for k in flags):raise ValueError('capture_cleanup_busy')
                        try:return 200,self.call(owner,{'op':'prune'})
                        finally:self.clear_exports(scope)
                    if op=='capture-set':
                        if body['enabled']:
                            status,health=self.broker.invoke(owner,'/health',{})
                            if status!=200 or health.get('capture_audit',{}).get('count_control_version')!=1:raise ValueError('capture_count_upgrade_required')
                        result=self.call(owner,{'op':'set','enabled':body['enabled'],'request_limit':body['request_limit']})
                        observed=result.get('window',{})
                        if body['enabled']:
                            if observed.get('mode')!='count' or observed.get('request_limit')!=body['request_limit'] or not observed.get('session_id'):raise ValueError('capture_write_unconfirmed')
                        elif observed.get('enabled') is not False:raise ValueError('capture_write_unconfirmed')
                        return 200,result
                    if op=='capture-list':
                        result=self.call(owner,{'op':'list','offset':body['offset']})
                        for row in result.get('samples',[]):
                            if not SAMPLE.fullmatch(row['sample_id']):raise ValueError('capture_invalid_sample')
                            p=folder/(row['sample_id']+'.meta.json');private_file(p)
                            if p.exists():row['review']=json.loads(p.read_text())
                        return 200,result
                    sample_id=body['sample_id'];path=folder/(sample_id+'.json')
                    if op=='capture-body-prepare':return 200,self.prepare_bodies(owner,scope,sample_id)
                    if op=='capture-body-read':return 200,self.read_original(scope,body,'bodies')
                    if op=='capture-raw-prepare':return 200,self.prepare_original(owner,scope,sample_id)
                    if op=='capture-raw-read':return 200,self.read_original(scope,body)
                    if op=='capture-prepare':
                        value=self.call(owner,{'op':'export','sample_id':sample_id})
                        if value.get('source')!='captured_then_sanitized' or value.get('sample_id')!=sample_id or value.get('exact_original_replay') is not False:raise ValueError('capture_invalid_sample')
                        value['response_review']=response_review(value)
                        raw=json.dumps(value,ensure_ascii=False,indent=2).encode()
                        if len(raw)>MAX_EXPORT:raise ValueError('capture_export_too_large')
                        self.atomic(path,raw)
                        meta={'status':value.get('response',{}).get('status'),'path':value.get('request',{}).get('path'),
                              'complete':value.get('completeness',{}),'review':value['response_review'],'exported_at':int(self.clock()),
                              'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'mtime_ns':path.stat().st_mtime_ns}
                        self.atomic(folder/(sample_id+'.meta.json'),json.dumps(meta).encode())
                        return 200,{'sample_id':sample_id,'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'chunk_bytes':CHUNK}
                    private_file(path)
                    if not path.exists():raise ValueError('capture_sample_not_exported')
                    size=path.stat().st_size
                    if size>MAX_EXPORT:raise ValueError('capture_export_too_large')
                    meta_path=folder/(sample_id+'.meta.json');private_file(meta_path)
                    meta=json.loads(meta_path.read_text());digest=meta['sha256']
                    if size!=meta['bytes'] or path.stat().st_mtime_ns!=meta['mtime_ns']:raise ValueError('capture_sample_changed')
                    if digest!=body['sha256']:return 409,{'error':'capture_sample_changed'}
                    offset=body['offset']
                    if offset>size:raise ValueError('capture_invalid_request')
                    with path.open('rb') as f:f.seek(offset);chunk=f.read(CHUNK)
                    return 200,{'sample_id':sample_id,'offset':offset,'total':size,'sha256':digest,
                                'data':base64.b64encode(chunk).decode(),
                                'next_offset':offset+CHUNK if offset+CHUNK<size else None}
            finally:lock.release()
        except (ValueError,KeyError,TypeError,OSError) as error:
            code=str(error);allowed={'account_maintenance','account_not_registered','account_busy'}
            return 409,{'error':code if code in allowed or code.startswith('capture_') and len(code)<70 else 'capture_operation_failed'}
