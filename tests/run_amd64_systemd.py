"""Drive an explicitly named disposable full AMD64 Lima guest; no host mounts.

Prerequisite: start cpa-amd64-acceptance with LIMA_HOME=/private/tmp/cpa-amd64-lima.
Run provision once, then setup, reboot, after-reboot, limits, collect, stop.
Guest software provisioning needs distribution mirrors. Test traffic is local.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

R = Path(__file__).resolve().parents[1]
ENV = {**os.environ, 'LIMA_HOME': '/private/tmp/cpa-amd64-lima'}
NAME = 'cpa-amd64-acceptance'
OUT = R/'evidence/amd64-systemd'
OUT.mkdir(parents=True, exist_ok=True)


def lima(*args, **kwargs):
    return subprocess.run(['limactl', *args], env=ENV, check=True, **kwargs)


def guest(script):
    return lima('shell', NAME, 'sudo', 'bash', '-s', input=script, text=True)


def provision():
    guest('set -eu\ntest "$(uname -m)" = x86_64\napt-get update -qq\nDEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3 nftables libseccomp2 openssl\n')
    manifest = json.loads((R/'tests/fixtures/codex-candidate3/build-artifacts.json').read_text())['artifacts']
    with tempfile.TemporaryDirectory(prefix='cpa-amd64-stage-') as d:
        stage = Path(d)/'lab'; stage.mkdir(); (stage/'central').mkdir()
        for n in ('cli-proxy-api-linux-amd64', 'codex-bridge-linux-amd64'):
            src = R/'central'/n
            assert hashlib.sha256(src.read_bytes()).hexdigest() == manifest['central/'+n]
            shutil.copy2(src, stage/'central'/n)
        for src, dst in [('tests/amd64_systemd_guest.py', 'guest.py'), ('tests/codex_ws_fixture.py', 'codex_ws_fixture.py'), ('linux/network_guard.py', 'network_guard.py')]:
            shutil.copy2(R/src, stage/dst)
        # Reuse declarations only; the existing process-level test driver never runs.
        source = (R/'tests/codex_bridge_e2e.py').read_text().split('\ntry:\n', 1)[0]
        (stage/'fixture_library.py').write_text(source.replace("'expires_in':86400", "'expires_in':864000"))
        shutil.copytree(R/'codex_deploy', stage/'codex_deploy', ignore=shutil.ignore_patterns('__pycache__'))
        (stage/'AMD64_FIXTURE_ONLY').write_text('Synthetic fixtures only; no production mounts.\n')
        subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', str(stage/'fixture.key'), '-out', str(stage/'fixture.crt'), '-days', '2', '-subj', '/CN=offline-fixture', '-addext', 'subjectAltName=DNS:chatgpt.com,DNS:auth.openai.com,DNS:api.openai.com'], check=True, capture_output=True)
        bundle = Path(d)/'lab.tgz'
        with tarfile.open(bundle, 'w:gz') as tar:
            tar.add(stage, arcname='lab')
        lima('copy', str(bundle), NAME+':/tmp/cpa-amd64-lab.tgz')
    guest('''set -eu
test ! -e /lab/AMD64_FIXTURE_ONLY
tar -xzf /tmp/cpa-amd64-lab.tgz -C /
chmod 755 /lab /lab/central /lab/central/*
chmod 644 /lab/fixture.crt
useradd --system --no-create-home --shell /usr/sbin/nologin cpa-central
mkdir -p /lab/run/auth
chown -R cpa-central:cpa-central /lab/run
python3 - <<'PY'
import json
from pathlib import Path
Path('/lab/run/config.json').write_text(json.dumps({'host':'127.0.0.1','port':18318,'auth-dir':'/lab/run/auth','api-keys':['fictional-management-key-only'],'remote-management':{'secret-key':'fictional-management-key-only','disable-control-panel':True},'request-retry':0,'request-log':False,'debug':True}))
PY
cat > /etc/systemd/system/cpa-fixture.service <<'UNIT'
[Unit]
Description=Synthetic local SOCKS, TLS upstream and Claude controller
[Service]
ExecStart=/usr/bin/python3 -B /lab/guest.py mocks
Restart=on-failure
[Install]
WantedBy=multi-user.target
UNIT
cat > /etc/systemd/system/cpa-central.service <<'UNIT'
[Unit]
Description=Synthetic central candidate (no production accounts)
Wants=cpa-fixture.service
After=cpa-fixture.service
[Service]
User=cpa-central
Group=cpa-central
WorkingDirectory=/lab/run
Environment=CPA_CONTAINER_ROUTING=1 CPA_CONTAINER_SOCKET=/lab/run/controller.sock SSL_CERT_FILE=/lab/fixture.crt SSL_CERT_DIR=/lab/empty-ca
ExecStart=/usr/bin/python3 -B /lab/network_guard.py -- /lab/central/cli-proxy-api-linux-amd64 -config /lab/run/config.json -local-model
Restart=on-failure
[Install]
WantedBy=multi-user.target
UNIT
python3 /lab/codex_deploy/render.py --app /lab --output /lab/package --arch amd64 --endpoint 127.0.0.1:11080
python3 /lab/codex_deploy/install.py /lab/package
# Provisioning is complete. Block all non-loopback outbound *new* traffic;
# only replies on the SSH management connection may leave this test guest.
nft add table inet cpa_fixture_offline
nft 'add chain inet cpa_fixture_offline output { type filter hook output priority 10; policy accept; }'
nft 'add rule inet cpa_fixture_offline output oifname != "lo" ct direction original reject'
nft list table inet cpa_fixture_offline > /lab/offline.nft
cat > /etc/systemd/system/cpa-fixture-offline.service <<'UNIT'
[Unit]
Before=cpa-fixture.service cpa-central.service cpa-codex-bridge.service
[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/sbin/nft -f /lab/offline.nft
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable cpa-fixture-offline.service
''')


parser = argparse.ArgumentParser()
parser.add_argument('action', choices=['provision', 'setup', 'reboot', 'after-reboot', 'limits', 'recovery', 'installer-check', 'firewall-failure', 'collect', 'stop'])
args = parser.parse_args()
if args.action == 'provision':
    provision()
elif args.action == 'reboot':
    # Power-cycle the whole isolated VM. A different kernel boot_id is mandatory.
    lima('stop', NAME)
    lima('start', '--tty=false', NAME)
elif args.action == 'stop':
    lima('stop', NAME)
elif args.action == 'collect':
    r = lima('shell', NAME, 'sudo', 'cat', '/lab/result.json', capture_output=True, text=True)
    (OUT/'result.json').write_text(r.stdout)
    r = lima('shell', NAME, 'sudo', 'journalctl', '-u', 'cpa-codex-bridge', '-u', 'cpa-central', '-b', '--no-pager', capture_output=True, text=True)
    (OUT/'services.log').write_text(r.stdout)
else:
    for src, dst in [('tests/amd64_systemd_guest.py', 'guest.py'), ('codex_deploy/install.py', 'codex_deploy/install.py')]:
        lima('copy', str(R/src), NAME+':/tmp/cpa-fixture-update')
        guest('cp /tmp/cpa-fixture-update /lab/'+dst+'\n')
    guest('set -eu\npython3 -B /lab/guest.py '+args.action+'\n')
