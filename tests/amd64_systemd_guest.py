"""Synthetic systemd acceptance, ONLY inside the disposable /lab AMD64 VM.

Uses the existing offline mock classes; never reads a production account.
Host runner installs /lab/AMD64_FIXTURE_ONLY as an explicit safety guard.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import signal
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

ROOT = Path('/lab')
if not (ROOT/'AMD64_FIXTURE_ONLY').exists() or platform.machine() != 'x86_64':
    raise SystemExit('disposable_amd64_fixture_required')
sys.path.insert(0, str(ROOT))
import fixture_library as f

KEY = 'fictional-management-key-only'
BASE = 'http://127.0.0.1:18318'
BRIDGE = 'cpa-codex-bridge.service'
CENTRAL = 'cpa-central.service'
RESULT = ROOT/'result.json'


def sh(*args):
    return subprocess.check_output(args, text=True).strip()


def wait(fn, timeout=120):
    end = time.monotonic()+timeout
    while time.monotonic() < end:
        try:
            value = fn()
            if value:
                return value
        except (OSError, ValueError, subprocess.CalledProcessError):
            pass
        time.sleep(.5)
    raise AssertionError('condition timed out: '+str(fn))


def call(path, body=None, method=None):
    req = urllib.request.Request(BASE+path, data=None if body is None else json.dumps(body).encode(),
        method=method, headers={'Authorization': 'Bearer '+KEY, 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def model(provider):
    if provider == 'claude':
        code, body = call('/v1/messages', {'model': 'test-project-shared', 'max_tokens': 8,
            'messages': [{'role': 'user', 'content': 'claude-isolation-amd64'}]})
        assert code == 200 and b'CLAUDE_FIXTURE_OK' in body, (code, body)
    else:
        code, body = call('/codex/v1/responses', {'model': 'gpt-6-sol', 'input': 'fixture hello', 'stream': False})
        assert code == 200 and b'CODEX_FIXTURE_OK' in body, (code, body)


def pid(unit):
    return int(sh('systemctl', 'show', unit, '-p', 'MainPID', '--value'))


def record(name, **fields):
    data = json.loads(RESULT.read_text()) if RESULT.exists() else {
        'platform': platform.platform(), 'machine': platform.machine(),
        'virtualization': 'QEMU TCG full x86_64 guest on ARM64 Mac; not native CPU performance',
        'production_changed': False, 'real_accounts_used': False, 'checks': []}
    data['checks'].append({'name': name, 'passed': True, **fields})
    RESULT.write_text(json.dumps(data, indent=2)+'\n')
    print(name, 'PASS', flush=True)


def mocks():
    # The existing test helper routes every allowed SOCKS destination to this
    # local TLS server. No DNS lookup or upstream connection takes place.
    f.upstream = f.http.server.ThreadingHTTPServer(('127.0.0.1', 18443), f.Upstream)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(ROOT/'fixture.crt', ROOT/'fixture.key')
    f.upstream.socket = ctx.wrap_socket(f.upstream.socket, server_side=True)
    threading.Thread(target=f.upstream.serve_forever, daemon=True).start()
    proxy = f.TCP(('127.0.0.1', 11080), f.Socks)
    threading.Thread(target=proxy.serve_forever, daemon=True).start()
    sock = ROOT/'run/controller.sock'; sock.unlink(missing_ok=True)
    controller = f.Unix(str(sock), f.Controller); sock.chmod(0o666)
    threading.Thread(target=controller.serve_forever, daemon=True).start()
    while True:
        time.sleep(1)


def setup():
    subprocess.run(['systemctl', 'start', 'cpa-fixture.service'], check=True)
    wait(lambda: (ROOT/'run/controller.sock').exists())
    subprocess.run(['systemctl', 'mask', '--runtime', BRIDGE], check=True)
    subprocess.run(['systemctl', 'start', CENTRAL], check=True)
    wait(lambda: call('/healthz')[0] == 200)
    model('claude')
    assert pid(BRIDGE) == 0
    record('central-cold-start-and-claude-with-bridge-masked')
    subprocess.run(['systemctl', 'unmask', '--runtime', BRIDGE], check=True)
    subprocess.run(['systemctl', 'start', BRIDGE], check=True)
    wait(lambda: Path('/run/cpa-codex/admin.sock').exists())
    proxy = {'id': 'a', 'url': 'socks5h://fixture:fixture@127.0.0.1:11080', 'enabled': True, 'max_connections': 8}
    code, body = call('/v8/management/codex/proxies', proxy, 'PUT'); assert code == 200, (code, body)
    code, body = call('/v8/management/codex/oauth', {'provider': 'codex', 'proxy_url': 'cpa-socks://a', 'is_webui': False})
    assert code == 200, (code, body)
    state = json.loads(body)['state']
    assert call('/v8/management/oauth/callback', {'provider': 'codex', 'state': state, 'code': 'fictional-code'})[0] == 200
    wait(lambda: json.loads(call('/v8/management/codex/accounts')[1])['accounts'])
    wait(lambda: bool(json.loads(call('/codex/v1/models')[1]).get('data')))
    model('codex'); model('claude')
    record('native-amd64-binaries-systemd-socks-and-claude-synthetic-replies',
        binary_hashes={n: hashlib.sha256((ROOT/'central'/n).read_bytes()).hexdigest()
            for n in ('cli-proxy-api-linux-amd64', 'codex-bridge-linux-amd64')})
    state = {'boot_id': Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
        'auth': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT/'run/auth').glob('*.json')},
        'proxies': hashlib.sha256(Path('/var/lib/cpa-codex-bridge/proxies.json').read_bytes()).hexdigest()}
    (ROOT/'before-reboot.json').write_text(json.dumps(state))
    assert state['auth'], 'no persisted fictional auth'
    subprocess.run(['systemctl', 'enable', CENTRAL, 'cpa-fixture.service'], check=True)


def after_reboot():
    old = json.loads((ROOT/'before-reboot.json').read_text())
    boot = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    assert boot != old['boot_id'], 'guest did not reboot'
    wait(lambda: call('/healthz')[0] == 200)
    wait(lambda: Path('/run/cpa-codex/admin.sock').exists())
    wait(lambda: bool(json.loads(call('/codex/v1/models')[1]).get('data')))
    assert sh('systemctl', 'is-active', 'cpa-codex-firewall.service') == 'active'
    model('claude'); model('codex')
    auth = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT/'run/auth').glob('*.json')}
    assert auth == old['auth'], 'credential contents unexpectedly changed'
    assert hashlib.sha256(Path('/var/lib/cpa-codex-bridge/proxies.json').read_bytes()).hexdigest() == old['proxies']
    record('whole-guest-reboot-autostart-persisted-account-and-proxy', before_boot=old['boot_id'], after_boot=boot,
        credentials_unchanged=True, firewall_before_bridge=sh('systemctl', 'show', BRIDGE, '-p', 'After', '--value'))


def stress(mode, group):
    # Place a disposable helper in the actual bridge service cgroup, then test
    # its enforced limits. Never run on the host or another service cgroup.
    if not group.endswith('/cpa-codex-bridge.service'):
        raise RuntimeError('wrong_fixture_cgroup')
    Path(group, 'cgroup.procs').write_text(str(os.getpid()))
    if mode == 'cpu':
        end = time.monotonic()+8
        while time.monotonic() < end:
            pass
    else:
        Path('/proc/self/oom_score_adj').write_text('1000')
        chunks = []
        for _ in range(64):
            chunks.append(bytearray(8 << 20))
            time.sleep(.01)
        raise AssertionError('512 MiB allocation survived 160 MiB limit')


def limits():
    main = pid(CENTRAL)
    group = Path('/sys/fs/cgroup'+sh('systemctl', 'show', BRIDGE, '-p', 'ControlGroup', '--value'))
    values = {n: (group/n).read_text().strip() for n in ('memory.high', 'memory.max', 'memory.swap.max', 'cpu.max', 'pids.max')}
    assert values == {'memory.high': '100663296', 'memory.max': '167772160', 'memory.swap.max': '0', 'cpu.max': '50000 100000', 'pids.max': '64'}, values
    proc_limits = Path('/proc/'+str(pid(BRIDGE))+'/limits').read_text()
    assert any('Max open files' in l and l.split()[-3:-1] == ['512', '512'] for l in proc_limits.splitlines()), proc_limits
    def counters(file):
        return {k: int(v) for k, v in (line.split() for line in (group/file).read_text().splitlines())}
    done = {x['name'] for x in json.loads(RESULT.read_text())['checks']}
    if 'actual-bridge-cgroup-cpu-throttled-claude-responds' not in done:
        cpu0 = counters('cpu.stat')
        p = subprocess.Popen([sys.executable, __file__, 'stress', '--mode', 'cpu', '--group', str(group)])
        model('claude'); p.wait(timeout=60); assert p.returncode == 0
        cpu1 = counters('cpu.stat'); assert cpu1['nr_throttled'] > cpu0['nr_throttled']
        record('actual-bridge-cgroup-cpu-throttled-claude-responds', limits=values,
            throttled_periods=cpu1['nr_throttled']-cpu0['nr_throttled'], open_files_limit=512)
    mem0 = counters('memory.events')
    restart0 = int(sh('systemctl', 'show', BRIDGE, '-p', 'NRestarts', '--value'))
    # First observe the soft threshold, then temporarily lift only memory.high
    # so the hard-cap test cannot spend minutes in reclaim throttling under TCG.
    # Restore the original soft threshold even when the probe fails.
    high = (group/'memory.high').read_text()
    (group/'memory.high').write_text('max')
    p = subprocess.Popen([sys.executable, __file__, 'stress', '--mode', 'memory', '--group', str(group)])
    try:
        p.wait(timeout=90)
        assert p.returncode == -signal.SIGKILL, p.returncode
    finally:
        if p.poll() is None:
            p.kill(); p.wait()
        try:
            (group/'memory.high').write_text(high)
        except OSError:
            # OOMPolicy=stop removes the service cgroup. The restarted unit
            # reapplies MemoryHigh from its unchanged service definition.
            pass
    kernel = sh('journalctl', '-k', '-b', '--no-pager', '--grep', 'oom-kill:')
    assert 'oom_memcg=/system.slice/cpa-codex-bridge.service' in kernel and 'pid='+str(p.pid)+',' in kernel
    wait(lambda: pid(BRIDGE) > 0 and (group/'memory.high').read_text().strip() == high.strip())
    model('claude'); assert pid(CENTRAL) == main
    record('actual-bridge-cgroup-memory-cap-enforced', killed_fixture_pid=p.pid, central_pid_unchanged=True,
        systemd_restarts=int(sh('systemctl', 'show', BRIDGE, '-p', 'NRestarts', '--value'))-restart0,
        soft_limit_temporarily_lifted_for_hard_cap_probe=True, soft_limit_restored=(group/'memory.high').read_text().strip())


def recovery():
    # Exercise the other boot ordering: bridge directory already exists when
    # central enters its mount namespace. This restart is test-fixture-only.
    subprocess.run(['systemctl', 'restart', CENTRAL], check=True)
    wait(lambda: call('/healthz')[0] == 200)
    wait(lambda: any(x.get('id') == 'gpt-6-sol' for x in json.loads(call('/codex/v1/models')[1]).get('data', [])))
    model('codex'); model('claude')
    main = pid(CENTRAL)
    wait(lambda: pid(BRIDGE) > 0)
    old = pid(BRIDGE); os.kill(old, signal.SIGKILL)
    model('claude')
    wait(lambda: pid(BRIDGE) not in (0, old))
    wait(lambda: Path('/run/cpa-codex/admin.sock').exists())
    model('codex'); model('claude'); assert pid(CENTRAL) == main
    record('systemd-crash-restart-new-codex-task-central-unchanged', old_bridge_pid=old, new_bridge_pid=pid(BRIDGE))


def installer_check():
    main = pid(CENTRAL)
    subprocess.run(['systemctl', 'stop', BRIDGE], check=True)
    backup = ROOT/'installer-original'; backup.mkdir(exist_ok=False)
    # Only this disposable installation's service/config files move; account
    # and proxy state remain in place, and the kernel firewall stays loaded.
    paths = ['/etc/cpa-codex', '/etc/systemd/system/cpa-codex-bridge.service',
        '/etc/systemd/system/cpa-codex-firewall.service', '/etc/systemd/system/cpa-central.service.d/20-codex.conf']
    for p in paths:
        shutil.move(p, backup/Path(p).name)
    subprocess.run([sys.executable, '/lab/codex_deploy/install.py', '/lab/package'], check=True)
    assert Path('/etc/cpa-codex').stat().st_mode & 0o777 == 0o755
    assert pid(BRIDGE) == 0, 'installer unexpectedly started bridge'
    assert pid(CENTRAL) == main
    model('claude')
    subprocess.run(['systemctl', 'start', BRIDGE], check=True)
    wait(lambda: Path('/run/cpa-codex/admin.sock').exists())
    model('codex')
    record('fixed-installer-policy-permissions-no-automatic-restarts', directory_mode='0755', central_pid_unchanged=True)


def firewall_failure():
    main = pid(CENTRAL)
    path = Path('/etc/cpa-codex/egress.nft'); saved = path.read_text()
    subprocess.run(['systemctl', 'stop', BRIDGE], check=True)
    subprocess.run(['systemctl', 'stop', 'cpa-codex-firewall.service'], check=True)
    # Stopping the guard must not remove its already loaded kernel rules.
    before = sh('nft', 'list', 'table', 'inet', 'cpa_codex')
    try:
        path.write_text('this is intentionally invalid fixture syntax\n')
        failed = subprocess.run(['systemctl', 'start', BRIDGE], capture_output=True, text=True)
        assert failed.returncode != 0 and pid(BRIDGE) == 0
        assert sh('nft', 'list', 'table', 'inet', 'cpa_codex') == before
        model('claude'); assert pid(CENTRAL) == main
        record('failed-systemd-firewall-blocks-only-bridge-retains-deny-rules', central_pid_unchanged=True)
    finally:
        path.write_text(saved)
        subprocess.run(['systemctl', 'reset-failed', BRIDGE, 'cpa-codex-firewall.service'], check=True)
        subprocess.run(['systemctl', 'start', BRIDGE], check=True)
    wait(lambda: Path('/run/cpa-codex/admin.sock').exists())
    model('codex'); model('claude'); assert pid(CENTRAL) == main
    record('firewall-config-rollback-restores-codex-without-central-restart')


parser = argparse.ArgumentParser()
parser.add_argument('action', choices=['mocks', 'setup', 'after-reboot', 'limits', 'recovery', 'installer-check', 'firewall-failure', 'stress'])
parser.add_argument('--mode'); parser.add_argument('--group')
args = parser.parse_args()
if args.action == 'stress':
    stress(args.mode, args.group)
else:
    {'mocks': mocks, 'setup': setup, 'after-reboot': after_reboot, 'limits': limits, 'recovery': recovery,
        'installer-check': installer_check, 'firewall-failure': firewall_failure}[args.action]()
