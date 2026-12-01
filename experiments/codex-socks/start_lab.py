import pathlib,subprocess,shutil
r=pathlib.Path(__file__).resolve().parent;stage=r/'stage';stage.mkdir(exist_ok=True);stage.chmod(0o777)
for f in ['lab-arm64','run.py','network_guard.py','bridge_guard.py']:
 shutil.copy2(r/f,stage/f);(stage/f).chmod(0o755 if f=='lab-arm64' else 0o644)
cli=['docker','--context','colima-cpa-local'];name='cpa-codex-bridge-lab-20261201'
p=subprocess.run(cli+['inspect','--format','{{.State.Running}}',name],capture_output=True,text=True)
if p.returncode==0:
 if p.stdout.strip()=='true':raise RuntimeError('test still running')
 subprocess.run(cli+['rm',name],check=True)
subprocess.run(cli+['create','--name',name,'--network','none','--memory','512m','--cpus','2','--user','1001:1001','--cap-drop','ALL','--security-opt','no-new-privileges','--entrypoint','python3','cpa-management-candidate:runtime-base','-B','/lab/run.py'],check=True)
subprocess.run(cli+['cp',str(stage),name+':/lab'],check=True)
subprocess.run(cli+['start',name],check=True)
