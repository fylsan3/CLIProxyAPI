"""Run the shipped example as separate client processes against a test-only HTTP hop."""
import http.client,http.server,json,os,subprocess,sys,threading,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'evidence/claude-code-build/client-acceptance'

def run(containers,port,key,report,docker,wait,cli_pids,idle,folder,restart,get_controller):
    OUT.mkdir(exist_ok=True);calls=[];mode={'drop':False};children=[];cases=report['cases']
    report['lower_level_suites_rerun']=False
    report['client']='examples/claude_code_async_client.py (separate CLI processes)'
    class Proxy(http.server.BaseHTTPRequestHandler):
        protocol_version='HTTP/1.1'
        def log_message(self,*args):pass
        def forward(self):
            raw=self.rfile.read(int(self.headers.get('Content-Length',0)))
            if mode['drop']:
                calls.append({'method':self.command,'path':self.path,'status':'connection_dropped'})
                self.close_connection=True;return
            upstream=http.client.HTTPConnection('127.0.0.1',port,timeout=30)
            try:
                upstream.request(self.command,self.path,raw,{'Content-Type':'application/json','Authorization':self.headers.get('Authorization','')})
                response=upstream.getresponse();body=response.read()
                calls.append({'method':self.command,'path':self.path,'status':response.status})
                self.send_response(response.status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)));self.send_header('Connection','close');self.end_headers();self.wfile.write(body)
            except (OSError,http.client.HTTPException):self.close_connection=True
            finally:upstream.close()
        do_POST=forward
        do_GET=forward
    proxy=http.server.ThreadingHTTPServer(('127.0.0.1',0),Proxy)
    threading.Thread(target=proxy.serve_forever,daemon=True).start()
    env=dict(os.environ,CPA_URL='http://127.0.0.1:'+str(proxy.server_port),CPA_API_KEY=key,PYTHONUNBUFFERED='1')
    example=[sys.executable,'-B',str(ROOT/'examples/claude_code_async_client.py')]
    def parse(raw):
        values=[];decoder=json.JSONDecoder();raw=raw.strip()
        while raw:
            value,end=decoder.raw_decode(raw);values.append(value);raw=raw[end:].strip()
        return values
    def cli(label,*args,expected=0):
        result=subprocess.run(example+list(args),env=env,text=True,capture_output=True,timeout=45)
        (OUT/(label+'.stdout')).write_text(result.stdout);(OUT/(label+'.stderr')).write_text(result.stderr)
        assert result.returncode==expected,(label,result.returncode,result.stderr,result.stdout)
        return parse(result.stdout) if expected==0 else []
    def begin(*args):
        p=subprocess.Popen(example+list(args),env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE);children.append(p);return p
    def model_count(account):
        return int(docker('exec',containers[account.upper()],'python3','-c',"from pathlib import Path;p=Path('/state/mock-model-events.jsonl');print(len(p.read_text().splitlines()) if p.exists() else 0)"))
    def submissions():return sum(c['method']=='POST' and c['path']=='/v1/claude-code/tasks' for c in calls)
    def dropped():return sum(c['status']=='connection_dropped' for c in calls)
    try:
        for account,seconds in (('a',20),('b',60)):
            docker('exec',containers[account.upper()],'sh','-c','echo '+str(seconds)+' > /tmp/model-delay')
        ids={};paths={};elapsed={}
        for account in ('a','b'):
            path=folder/(account+'.id');start=time.monotonic()
            value=cli('submit-'+account,'submit','--account',account,'--message','Please only reply OK','--model','claude-sonnet-4-6','--save-id',str(path))[0]
            elapsed[account]=round(time.monotonic()-start,3)
            ids[account]=value['id'];paths[account]=path
            assert path.read_text()==value['id']+'\n' and path.stat().st_mode&0o777==0o600
            assert not value['finished'] and elapsed[account]<3
        assert ids['a']!=ids['b'];wait(lambda:model_count('a')==1 and model_count('b')==1)
        cases['example_submit_A_B_exits_immediately_saves_distinct_private_IDs']=True
        report['submission_seconds']=elapsed
        for account in ('a','b'):
            value=cli('status-'+account,'status','--id-file',str(paths[account]))[0]
            assert value['id']==ids[account] and value['account']==account and not value['cleanup_complete']
        cases['new_client_process_reads_original_IDs']=True
        # Actual broken HTTP connections, then a completely new client process.
        mode['drop']=True
        first=begin('resume','--id-file',str(paths['a']));wait(lambda:dropped()>=2)
        assert first.poll() is None;first.kill();first.communicate(timeout=5)
        baseline=dropped();second=begin('resume','--id-file',str(paths['a']));wait(lambda:dropped()>=baseline+2)
        assert second.poll() is None and submissions()==2
        cases['connection_loss_and_client_process_restart_do_not_resubmit']=True
        # Return the network, but kill the controller; the sample must tolerate 503.
        controller=get_controller();controller.kill();controller.wait(timeout=10);mode['drop']=False
        wait(lambda:sum(c['status']==503 for c in calls)>=2)
        assert second.poll() is None
        wait(lambda:idle('a'),seconds=30)
        restart()
        stdout,stderr=second.communicate(timeout=30)
        (OUT/'resume-after-restart.stdout').write_text(stdout);(OUT/'resume-after-restart.stderr').write_text(stderr)
        assert second.returncode==0,(stdout,stderr)
        receipt=parse(stdout)[0]
        assert receipt['id']==ids['a'] and receipt['state']=='succeeded' and receipt['cleanup_complete'] and receipt['result']['result']=='OK'
        again=cli('result-A','result','--id-file',str(paths['a']))[0]
        assert again['result']==receipt['result']
        cases['resume_survives_503_and_fetches_reply_completed_during_controller_outage']=True
        # Separate example command cancels B and waits for affirmative cleanup.
        values=cli('cancel-B','cancel','--id-file',str(paths['b']),'--wait')
        assert len(values)==2 and values[0]['cancel_requested']
        assert values[-1]['id']==ids['b'] and values[-1]['state']=='cancelled' and values[-1]['finished'] and values[-1]['cleanup_complete']
        status=cli('cancelled-B-status','status','--id-file',str(paths['b']))[0]
        assert status['state']=='cancelled' and status['cleanup_complete']
        cases['example_cancel_wait_confirms_B_cleanup_after_controller_restart']=True
        cli('existing-ID-rejected','submit','--account','a','--message','must not execute','--save-id',str(paths['a']),expected=2)
        assert submissions()==2 and model_count('a')==1 and model_count('b')==1
        cases['existing_ID_file_rejects_duplicate_submission']=True
        assert idle('a') and idle('b')
        cases['no_duplicate_model_requests_and_no_remaining_CLI']=True
        report['model_requests']={'a':model_count('a'),'b':model_count('b')}
        report['passed']=True
    finally:
        mode['drop']=False
        for p in children:
            if p.poll() is None:p.kill();p.communicate(timeout=5)
        proxy.shutdown();proxy.server_close()
        (OUT/'http-events.json').write_text(json.dumps(calls,indent=2))
