"""Compile the effective candidate and run affected Go tests without networking.

Only synthetic fixtures are used. No account directories, host credentials,
production containers, or Docker socket are mounted into test containers.
"""
import argparse, hashlib, io, json, os, re, shutil, subprocess, sys, tarfile, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from build_inputs import verify_source
from build import check_overrides
from host_runtime import docker_cli

CASES = {
    'codex-registration': ('./sdk/cliproxy', '^Test(CodexBridge|RuntimeAuthSyncHook|HandleAuthUpdates_)'),
    'codex-bridge': ('./sdk/codexbridge', '^TestBridge'),
    'codex-http': ('./internal/runtime/executor/helps', '^TestCodexBridge'),
    'codex-ws': ('./internal/runtime/executor', '^TestCodexBridge'),
    'codex-routing': ('./internal/api', '^TestCodexBridge'),
    'claude-executor': ('./internal/runtime/executor', '^Test(Claude|InjectClaude|CheckSystem|Container)'),
    'usage-and-stream': ('./internal/runtime/executor/helps', 'Test.*(Claude|Usage|Stream|SSE)'),
    'claude-auth': ('./internal/auth/claude', 'Test'),
    'refresh-and-scheduling': ('./sdk/cliproxy/auth', 'Test.*(Refresh|Cooldown|Quota|SessionAffinity|StreamRewriter|ModelPool|Atomic)'),
    'container-affinity': ('./internal/api/handlers/management', 'TestContainerAffinity'),
    'management-v8': ('./internal/api', 'Test.*(ManagementV8|SessionAffinity)'),
    'claude-handler': ('./sdk/api/handlers/claude', 'Test'),
    'claude-to-chat': ('./internal/translator/claude/openai/chat-completions', 'Test'),
    'claude-to-responses': ('./internal/translator/claude/openai/responses', 'Test'),
    'worker-wire': (None, 'Test'),
}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--image', default='cpa-management-candidate:runtime-base')
    parser.add_argument('--cases', nargs='+', choices=list(CASES), default=list(CASES))
    args = parser.parse_args()
    verify_source(ROOT)
    check_overrides()
    tool = Path(os.environ['CPA_BUILD_TOOLS'])
    evidence = ROOT/'evidence/upgrade-8110'
    evidence.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, GOROOT=str(tool/'go'), GOMODCACHE=str(tool/'modules'),
               GOCACHE='/tmp/cpa-linux-candidate-cache', GOOS='linux', GOARCH='arm64',
               CGO_ENABLED='0', GOTOOLCHAIN='local', GOENV='off', GOPROXY='off',
               GOSUMDB='off', GOWORK='off', GOFLAGS='')
    report = {'real_accounts_used': False, 'production_changed': False,
              'network': 'none', 'platform': 'linux/arm64', 'image': args.image, 'cases': {}}
    with tempfile.TemporaryDirectory(prefix='cpa-upgrade-8110-') as folder:
        root = Path(folder)
        module = root/'module'
        shutil.copytree(ROOT/'source', module)
        mapping = json.loads((ROOT/'overlay-inputs.json').read_text())
        for target, source in mapping.items():
            path = module/target
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT/source, path)
        for name in args.cases:
            package, pattern = CASES[name]
            binary = root/(name+'.test')
            command = [str(tool/'go/bin/go'), 'test', '-c', '-mod=readonly', '-p', '2', '-o', str(binary)]
            if package:
                command.append(package)
            else:
                worker = module/'cmd/upgrade-worker-test'
                worker.mkdir()
                for path in mapping:
                    if path.startswith('cmd/server/offline_') and path.endswith('.go'):
                        shutil.copy2(module/path, worker/Path(path).name)
                for test in ['provider_transport_test.go', 'oauth_native_capture_test.go']:
                    shutil.copy2(ROOT/'tests'/test, worker/test)
                command += ['-tags', 'cpa_offline', './cmd/upgrade-worker-test']
            compile_result = subprocess.run(command, cwd=module, env=env, capture_output=True, text=True)
            (evidence/(name+'-build.log')).write_text(compile_result.stdout+compile_result.stderr)
            if compile_result.returncode:
                report['cases'][name] = {'compiled': False, 'passed': False}
                print(name, 'COMPILE FAILED', compile_result.stderr[-1800:], flush=True)
                continue
            bundle = io.BytesIO()
            with tarfile.open(fileobj=bundle, mode='w:gz') as archive:
                archive.add(binary, arcname='case')
                if package:
                    archive.add(module/package.removeprefix('./'), arcname='package')
            bootstrap = """import sys,subprocess,json,tarfile,io
from pathlib import Path
root=Path('/tmp/test');root.mkdir()
with tarfile.open(fileobj=io.BytesIO(sys.stdin.buffer.read()),mode='r:gz') as a:a.extractall(root)
p=root/'case';p.chmod(0o700)
cwd=root/'package'
r=subprocess.run([str(p),'-test.v','-test.parallel=2','-test.timeout=180s','-test.run',sys.argv[1]],cwd=cwd if cwd.exists() else root,capture_output=True,text=True)
print(r.stdout+r.stderr)
sample=Path('/tmp/oauth-native-capture.json')
if sample.exists():print('FIXTURE_CAPTURE='+sample.read_text().replace('\\n',''))
sys.exit(r.returncode)
"""
            command = docker_cli()+['run', '--rm', '--pull=never', '-i', '--network', 'none',
                      '--user', '1001:1001', '--read-only', '--cap-drop', 'ALL',
                      '--security-opt', 'no-new-privileges', '--memory', '768m', '--cpus', '2',
                      '-e', 'GOMAXPROCS=2', '--tmpfs', '/tmp:rw,exec,nosuid,nodev,size=256m,mode=1777',
                      '--entrypoint', 'python3', args.image, '-B', '-c', bootstrap, pattern]
            run = subprocess.run(command, input=bundle.getvalue(), capture_output=True, timeout=210)
            output = (run.stdout+run.stderr).decode()
            (evidence/(name+'.log')).write_text(output)
            failures = re.findall(r'^--- FAIL: (.+)$', output, re.M)
            count = len(re.findall(r'^--- PASS:', output, re.M))
            report['cases'][name] = {'compiled': True, 'passed': run.returncode == 0 and count > 0,
                                    'top_level_passed': count, 'failures': failures,
                                    'binary_sha256': hashlib.sha256(binary.read_bytes()).hexdigest()}
            if name == 'worker-wire':
                for line in output.splitlines():
                    if line.startswith('FIXTURE_CAPTURE='):
                        (evidence/'worker-wire.json').write_text(json.dumps(json.loads(line.split('=',1)[1]), indent=2)+'\n')
            print(name, json.dumps(report['cases'][name]), flush=True)
            if failures: print(output[-2500:], flush=True)
    report['passed'] = all(case['passed'] for case in report['cases'].values())
    path = evidence/('summary-'+'-'.join(args.cases)+'.json')
    path.write_text(json.dumps(report, indent=2)+'\n')
    print('Report:', path, flush=True)
    return 0 if report['passed'] else 1

if __name__ == '__main__':
    raise SystemExit(main())
