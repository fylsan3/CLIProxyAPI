"""Run only disposable offline NewAPI/Codex integration; never loads account volumes."""
import argparse,json,os,shutil,subprocess,sys,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from host_runtime import docker_cli
from run_long_task_lab import SAMPLE
p=argparse.ArgumentParser();p.add_argument('--central',required=True);p.add_argument('--newapi',required=True);p.add_argument('--seconds',type=int,default=6);a=p.parse_args()
D=docker_cli();name='cpa-newapi-codex-'+str(int(time.time()));out=ROOT/'evidence'/name;out.mkdir(parents=True)
def docker(*args,check=True):return subprocess.run(D+list(args),capture_output=True,text=True,check=check,timeout=60).stdout.strip()
with tempfile.TemporaryDirectory(prefix=name) as temp:
    stage=Path(temp)/'lab';stage.mkdir();app=stage/'app';app.mkdir()
    for f in ROOT.glob('*.py'):shutil.copy2(f,app/f.name)
    shutil.copytree(ROOT/'linux',app/'linux',ignore=shutil.ignore_patterns('__pycache__'))
    for f in ['models.json','header-policy.json','VERSION','version.json','release.json']:
        if (ROOT/f).exists():shutil.copy2(ROOT/f,app/f)
    for f in ['long_task_lab.py','codex_ws_fixture.py','newapi_codex_lab.py']:shutil.copy2(ROOT/'tests'/f,stage/f)
    for source,dest in [(a.central,'central'),(a.newapi,'newapi'),(ROOT/'central/codex-bridge-linux-arm64','bridge')]:shutil.copy2(source,stage/dest);(stage/dest).chmod(0o755)
    subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-keyout',str(stage/'fixture.key'),'-out',str(stage/'fixture.crt'),'-days','2','-subj','/CN=offline-newapi-codex','-addext','subjectAltName=DNS:auth.openai.com,DNS:chatgpt.com,DNS:api.openai.com'],check=True,capture_output=True)
    for f in stage.rglob('*'):
        if f.is_dir():f.chmod(0o755)
        elif f.name not in ['central','newapi','bridge']:f.chmod(0o644)
    try:
        docker('create','--name',name,'--network','none','--memory','768m','--memory-swap','768m','--cpus','1','--pids-limit','256','--cap-drop','ALL','--cap-add','FOWNER','--cap-add','CHOWN','--cap-add','SETUID','--cap-add','SETGID','--cap-add','DAC_OVERRIDE','--security-opt','no-new-privileges','-e','CPA_LONG_TASK_FIXTURE=fictional-only','-e','CODEX_SILENT_ONLY=1','-e','ROLE=central','-e','TASK_SECONDS='+str(a.seconds),'--entrypoint','python3','cpa-management-candidate:runtime-base','-B','/lab/newapi_codex_lab.py')
        docker('cp',str(stage),name+':/lab');docker('start',name)
        (out/'manifest.json').write_text(json.dumps({'container':name,'seconds':a.seconds,'production_changed':False,'real_accounts_used':False,'network':'none'},indent=2))
        print('STARTED '+str(out),flush=True)
        until=time.monotonic()+a.seconds+240
        while time.monotonic()<until:
            info=json.loads(docker('inspect',name))[0]
            if not info['State']['Running']:break
            value=docker('exec',name,'python3','-c',SAMPLE,check=False)
            if value:
                with (out/'resources.jsonl').open('a') as f:f.write(value+'\n')
            time.sleep(5)
        else:raise RuntimeError('integration deadline exceeded')
        assert info['State']['ExitCode']==0,'integration failed; see '+str(out)
    finally:
        docker('cp',name+':/lab/run/.',str(out),check=False)
        logs=subprocess.run(D+['logs',name],capture_output=True,text=True);(out/'runner.log').write_text(logs.stdout+logs.stderr)
        docker('rm','-f',name,check=False)
        print('FINISHED '+str(out),flush=True)
print((out/'results.json').read_text())
