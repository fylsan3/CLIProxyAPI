"""Package only candidate binaries and fictional fixtures into a disposable container."""
import argparse,json,os,pathlib,shutil,subprocess,sys,tempfile,uuid
R=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from host_runtime import docker_cli
parser=argparse.ArgumentParser();mode=parser.add_mutually_exclusive_group();mode.add_argument('--extended',action='store_true');mode.add_argument('--isolation',action='store_true');args=parser.parse_args()
cli=docker_cli();name='cpa-codex-e2e-'+uuid.uuid4().hex[:10]
out=R/('evidence/codex-claude-isolation' if args.isolation else 'evidence/codex-bridge-extended' if args.extended else 'evidence/codex-bridge-e2e');out.mkdir(parents=True,exist_ok=True)
(out/'result.json').unlink(missing_ok=True)
with tempfile.TemporaryDirectory(prefix='codex-e2e-') as folder:
    stage=pathlib.Path(folder);stage.chmod(0o777)
    for src,dest in [('central/cli-proxy-api-linux-arm64','central'),('central/codex-bridge-linux-arm64','bridge'),('linux/network_guard.py','network_guard.py'),('tests/codex_bridge_e2e.py','driver.py'),('tests/codex_bridge_extended.py','extended.py'),('tests/codex_claude_isolation.py','isolation.py'),('tests/codex_ws_fixture.py','codex_ws_fixture.py')]:
        shutil.copy2(R/src,stage/dest);(stage/dest).chmod(0o755)
    subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-keyout',str(stage/'fixture.key'),'-out',str(stage/'fixture.crt'),'-days','1','-subj','/CN=offline-fixture','-addext','subjectAltName=DNS:chatgpt.com,DNS:auth.openai.com,DNS:api.openai.com'],check=True,capture_output=True)
    (stage/'fixture.key').chmod(0o644);(stage/'fixture.crt').chmod(0o644)
    try:
        subprocess.run(cli+['create','--name',name,'--network','none','-e','CODEX_EXTENDED='+('1' if args.extended else '0'),'-e','CODEX_ISOLATION='+('1' if args.isolation else '0'),'--memory','1024m','--cpus','2','--user','1001:1001','--cap-drop','ALL','--security-opt','no-new-privileges','--entrypoint','python3','cpa-management-candidate:runtime-base','-B','/lab/driver.py'],check=True,capture_output=True)
        subprocess.run(cli+['cp',str(stage),name+':/lab'],check=True)
        run=subprocess.run(cli+['start','-a',name],capture_output=True,text=True,timeout=180)
        (out/'runner.log').write_text(run.stdout+run.stderr)
        subprocess.run(cli+['cp',name+':/lab/run',str(out)],capture_output=True)
        copied=subprocess.run(cli+['cp',name+':/lab/result.json',str(out/'result.json')],capture_output=True)
        state=json.loads(subprocess.check_output(cli+['inspect',name],text=True))[0]['State']
        if state['ExitCode']!=0 or copied.returncode: print(run.stdout+run.stderr);raise SystemExit(1)
        print((out/'result.json').read_text())
    finally:
        subprocess.run(cli+['rm','-f',name],capture_output=True)
