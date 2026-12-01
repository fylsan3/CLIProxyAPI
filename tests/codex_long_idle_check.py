"""Run affected native websocket tests against effective sources, offline."""
import argparse, io, json, os, shutil, subprocess, sys, tarfile, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from build_inputs import verify_source
from host_runtime import docker_cli

parser=argparse.ArgumentParser()
parser.add_argument('--expect-old-failure',action='store_true')
args=parser.parse_args()
verify_source(ROOT)
tool=Path(os.environ['CPA_BUILD_TOOLS'])
env=dict(os.environ,GOROOT=str(tool/'go'),GOMODCACHE=str(tool/'modules'),GOCACHE='/tmp/cpa-linux-candidate-cache',GOOS='linux',GOARCH='arm64',CGO_ENABLED='0',GOTOOLCHAIN='local',GOENV='off',GOPROXY='off',GOSUMDB='off',GOWORK='off',GOFLAGS='')
pattern='^TestCodexWebsocketSilentTurnAllowsOneHour$' if args.expect_old_failure else '^Test(CodexWebsocket(SilentTurn|ActiveResponse|RawConn|CompletedIdle|DeadPeer|ReusedSession|DuplexLiveness|UnsolicitedPong)|InterruptExecutionSession)'
folder=ROOT/'evidence/codex-long-idle';folder.mkdir(parents=True,exist_ok=True)
with tempfile.TemporaryDirectory(prefix='codex-long-idle-') as temp:
    path=Path(temp);module=path/'module'
    shutil.copytree(ROOT/'source',module)
    for destination,source in json.loads((ROOT/'overlay-inputs.json').read_text()).items():
        target=module/destination;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/source,target)
    shutil.copy2(ROOT/'tests/codex_long_idle_test.go',module/'internal/runtime/executor/codex_long_idle_test.go')
    binary=path/'case'
    subprocess.run([str(tool/'go/bin/go'),'test','-c','-p','2','-mod=readonly','-o',str(binary),'./internal/runtime/executor'],cwd=module,env=env,check=True)
    bundle=io.BytesIO()
    with tarfile.open(fileobj=bundle,mode='w:gz') as archive:
        archive.add(binary,arcname='case')
        archive.add(module/'internal/runtime/executor',arcname='package')
    script="import io,tarfile,sys,subprocess;from pathlib import Path;p=Path('/tmp/check');p.mkdir();tarfile.open(fileobj=io.BytesIO(sys.stdin.buffer.read()),mode='r:gz').extractall(p);(p/'case').chmod(0o755);r=subprocess.run([str(p/'case'),'-test.v','-test.timeout=90s','-test.run',sys.argv[1]],cwd=p/'package');sys.exit(r.returncode)"
    result=subprocess.run(docker_cli()+['run','--rm','-i','--network','none','--memory','384m','--cpus','1','--cap-drop','ALL','--read-only','--tmpfs','/tmp:rw,exec,size=160m,mode=1777','--entrypoint','python3','cpa-management-candidate:runtime-base','-c',script,pattern],input=bundle.getvalue(),capture_output=True,timeout=110)
    output=result.stdout+result.stderr
    (folder/('before.log' if args.expect_old_failure else 'after.log')).write_bytes(output)
    print(output.decode(errors='replace'))
    if args.expect_old_failure:
        assert result.returncode!=0 and b'want 65 minutes' in output,'expected original 5-minute regression not reproduced'
    else:
        result.check_returncode()
