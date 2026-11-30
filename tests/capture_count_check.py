"""Production admission + archive code, fake requests only, isolated Go module."""
import json,os,subprocess,sys,tempfile
from pathlib import Path
R=Path(__file__).resolve().parents[1];T=Path(os.environ['CPA_BUILD_TOOLS'])
with tempfile.TemporaryDirectory(prefix='cpa-count-test-') as folder:
 p=Path(folder);(p/'go.mod').write_text('module github.com/router-for-me/CLIProxyAPI/v8\n\ngo 1.26\n')
 (p/'internal/accountheaders').mkdir(parents=True)
 (p/'internal/accountheaders/policy.go').write_bytes((R/'src/internal/accountheaders/policy.go').read_bytes())
 for source,target in [('offline_http_archive.go','archive.go'),('offline_capture_session.go','session.go'),('offline_header_policy.go','policy.go')]:
  text=(R/'src/cmd/server'/source).read_text().replace('//go:build cpa_offline','')
  if target=='policy.go':text+='\nfunc containerPlatformHeaders()(string,string){return "Linux","arm64"}\n'
  (p/target).write_text(text)
 source=(R/'src/cmd/server/offline_worker_entry.go').read_text();helpers=source[source.index('func safeFile('):source.index('func saveRecord(')]
 (p/'storage.go').write_text('package main\nimport("os";"syscall";"errors";"path/filepath")\n'+helpers)
 (p/'count_test.go').write_bytes((R/'tests/capture_count_test.go').read_bytes())
 env=dict(os.environ,GOROOT=str(T/'go'),GOCACHE='/tmp/cpa-archive-go-cache',GOPROXY='off',GOTOOLCHAIN='local',GOENV='off')
 if '--linux' in sys.argv:
  sys.path.insert(0,str(R));from host_runtime import docker_cli
  cli=docker_cli();binary=p/'count-test';env.update(GOOS='linux',GOARCH='arm64',CGO_ENABLED='0')
  subprocess.run([str(T/'go/bin/go'),'test','-c','-o',str(binary),'.'],env=env,cwd=p,check=True)
  image=json.loads((R/'image.json').read_text())['id'];ident=None
  try:
   ident=subprocess.check_output(cli+['run','-d','--network','none','--read-only','--user','1001:1001','--cap-drop','ALL','--security-opt','no-new-privileges','--memory','512m','--tmpfs','/tmp:rw,nosuid,nodev,exec,size=1g,mode=1777','--entrypoint','sleep',image,'3600'],text=True).strip()
   subprocess.run(cli+['exec','-i',ident,'python3','-c',"import sys,os;open('/tmp/count-test','wb').write(sys.stdin.buffer.read());os.chmod('/tmp/count-test',0o700)"],input=binary.read_bytes(),check=True)
   subprocess.run(cli+['exec',ident,'/tmp/count-test','-test.v'],check=True,timeout=60)
  finally:
   if ident:subprocess.run(cli+['rm','-f',ident],stdout=subprocess.DEVNULL,check=True)
 else:
  subprocess.run([str(T/'go/bin/go'),'test','-race','-count=1','-v','.'],env=env,cwd=p,check=True)
