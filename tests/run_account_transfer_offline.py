"""Run the bounded regression in an existing runtime image without host mounts."""
import io, pathlib, subprocess, tarfile, sys
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from host_runtime import docker_cli
out=io.BytesIO()
with tarfile.open(fileobj=out,mode="w") as tar:
 for path in list(ROOT.glob("*.py"))+[ROOT/"models.json"]+list((ROOT/"image").glob("*.py"))+[ROOT/"tests/account_transfer_test.py"]:
  tar.add(path,arcname="work/"+str(path.relative_to(ROOT)),recursive=False)
image=sys.argv[1]
p=subprocess.run(docker_cli()+["run","--rm","-i","--network","none","--read-only","--cap-drop","ALL","--tmpfs","/tmp:rw,nosuid,nodev,size=256m","--entrypoint","sh",image,"-c","tar --no-same-owner -xf - -C /tmp && python3 -B /tmp/work/tests/account_transfer_test.py"],input=out.getvalue(),stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
result=p.stdout.decode();print(result);(ROOT/"evidence").mkdir(exist_ok=True);(ROOT/"evidence/account-transfer-unit.txt").write_text(result)
raise SystemExit(p.returncode)
