"""Asynchronous Claude Code jobs. Standard library; no automatic submission retries."""
import argparse,http.client,json,os,time
from pathlib import Path
from urllib.parse import urlsplit
try:
    from .claude_code_client import APIError
except ImportError:
    from claude_code_client import APIError

class ClaudeTasksClient:
    def __init__(self,base_url,api_key):
        self.url=urlsplit(base_url);self.key=api_key
        if self.url.scheme not in ('http','https') or not self.url.hostname or self.url.username or self.url.password or self.url.query or self.url.fragment or not api_key:
            raise ValueError('Set a valid CPA URL and API key')
    def request(self,method,path,body=None):
        cls=http.client.HTTPSConnection if self.url.scheme=='https' else http.client.HTTPConnection
        c=cls(self.url.hostname,self.url.port,timeout=7500)
        try:
            c.request(method,self.url.path.rstrip('/')+'/v1/claude-code/tasks'+path,
                      json.dumps(body,ensure_ascii=False).encode() if body is not None else None,
                      {'Authorization':'Bearer '+self.key,'Content-Type':'application/json'})
            r=c.getresponse();data=json.loads(r.read())
            if not 200<=r.status<300:raise APIError(r.status,data)
            return data
        finally:c.close()
    @staticmethod
    def ident(value):
        import re
        if not isinstance(value,str) or not re.fullmatch(r'[0-9a-f]{32}',value):raise ValueError('Invalid task ID')
        return value
    def submit(self,account,prompt,model=None):
        body={'account':account,'prompt':prompt}
        if model is not None:body['model']=model
        return self.request('POST','',body)
    def status(self,task_id):return self.request('GET','/'+self.ident(task_id))
    def result(self,task_id):return self.request('GET','/'+self.ident(task_id)+'/result')
    def cancel(self,task_id):return self.request('POST','/'+self.ident(task_id)+'/cancel',{})
    def wait(self,task_id,seconds=7500,interval=1):
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            try:value=self.status(task_id)
            except APIError as error:
                if error.status not in (502,503,504):raise
                time.sleep(interval);continue
            except (OSError,http.client.HTTPException):
                time.sleep(interval);continue
            if value.get('finished') and value.get('cleanup_complete'):return self.result(task_id)
            time.sleep(interval)
        raise TimeoutError('Local wait expired; task was not automatically cancelled')

def main():
    p=argparse.ArgumentParser(description='Test CPA asynchronous Claude Code tasks')
    subs=p.add_subparsers(dest='op',required=True)
    submit=subs.add_parser('submit');submit.add_argument('--account',required=True);submit.add_argument('--message',required=True);submit.add_argument('--model');submit.add_argument('--save-id',help='Create a local ID file after submission; never stores an API key')
    for op in ('status','result','cancel','wait','resume'):
        sub=subs.add_parser(op);sub.add_argument('id',nargs='?');sub.add_argument('--id-file',help='Read an ID saved by submit --save-id')
        if op=='cancel':sub.add_argument('--wait',action='store_true',help='Wait until cleanup is confirmed')
    args=p.parse_args()
    url,key=os.environ.get('CPA_URL'),os.environ.get('CPA_API_KEY')
    if not url or not key:p.error('Set CPA_URL and CPA_API_KEY for the test endpoint')
    if args.op=='submit' and args.save_id and (Path(args.save_id).exists() or Path(args.save_id).is_symlink()):p.error('ID file already exists; use resume instead of submitting again')
    if args.op!='submit':
        if bool(args.id)==bool(args.id_file):p.error('Use exactly one task ID or --id-file')
        if args.id_file:args.id=Path(args.id_file).read_text().strip()
    c=ClaudeTasksClient(url,key)
    try:
        value=c.submit(args.account,args.message,args.model) if args.op=='submit' else getattr(c,'wait' if args.op=='resume' else args.op)(args.id)
        print(json.dumps(value,ensure_ascii=False,indent=2),flush=True)
        if args.op=='submit' and args.save_id:
            # Print the receipt first: if local saving fails, never resubmit automatically.
            fd=os.open(args.save_id,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600)
            with os.fdopen(fd,'w') as file:file.write(value['id']+'\n');file.flush();os.fsync(file.fileno())
        if args.op=='cancel' and args.wait:
            print(json.dumps(c.wait(args.id),ensure_ascii=False,indent=2))
    except Exception as e:print(str(e));return 1
    return 0
if __name__=='__main__':raise SystemExit(main())
