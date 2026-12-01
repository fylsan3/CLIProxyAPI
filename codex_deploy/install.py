"""Install a reviewed new bridge package. Never restart or edit Claude accounts."""
import argparse
import hashlib
import json
import os
import platform
import pwd
import shutil
import subprocess
import sys
from pathlib import Path
from render import nft_rules


def install(package):
    spec = json.loads((package/'manifest.json').read_text())
    if spec['platform'] != sys.platform:
        raise ValueError('target_platform_mismatch')
    arch = {'aarch64': 'arm64', 'arm64': 'arm64', 'x86_64': 'amd64'}.get(platform.machine())
    if spec['architecture'] != arch:
        raise ValueError('target_architecture_mismatch')
    binary = Path(spec['binary'])
    if hashlib.sha256(binary.read_bytes()).hexdigest() != spec['binary_sha256']:
        raise ValueError('candidate_binary_changed_rebuild_package')
    if json.loads((package/'endpoints.json').read_text()) != spec['endpoints']:
        raise ValueError('endpoint_manifest_mismatch')
    os.umask(0o077)
    if sys.platform == 'linux':
        if os.geteuid() != 0:
            raise ValueError('root_required_for_service_and_firewall_install')
        config = Path('/etc/cpa-codex'); units = Path('/etc/systemd/system')
        dropin = units/'cpa-central.service.d/20-codex.conf'
        if config.exists() or dropin.exists() or any((units/n).exists() for n in ('cpa-codex-bridge.service', 'cpa-codex-firewall.service')):
            raise ValueError('existing_installation_not_overwritten')
        pwd.getpwnam('cpa-central')
        if not Path('/usr/sbin/nft').exists():
            raise ValueError('nftables_required')
        subprocess.run(['systemd-sysusers', '-'], input='g cpa-codex -\nu cpa-codex-bridge - "CPA Codex bridge" /var/lib/cpa-codex-bridge\n', text=True, check=True)
        uid = pwd.getpwnam('cpa-codex-bridge').pw_uid
        rules = nft_rules(spec['endpoints'], uid)
        subprocess.run(['/usr/sbin/nft', '--check', '-f', '-'], input=rules, text=True, check=True)
        config.mkdir(mode=0o755)
        # umask 0077 protects private state but would turn this public,
        # credential-free policy directory into 0700. The bridge UID must
        # traverse it to read endpoints.json; file modes alone are insufficient.
        config.chmod(0o755)
        for name, content in [('egress.nft', rules), ('endpoints.json', (package/'endpoints.json').read_text())]:
            (config/name).write_text(content); (config/name).chmod(0o644)
        for name in ('cpa-codex-bridge.service', 'cpa-codex-firewall.service'):
            shutil.copyfile(package/name, units/name); (units/name).chmod(0o644)
        dropin.parent.mkdir(exist_ok=True)
        shutil.copyfile(package/'20-codex.conf', dropin); dropin.chmod(0o644)
        subprocess.run(['systemctl', 'daemon-reload'], check=True)
        subprocess.run(['systemctl', 'enable', 'cpa-codex-bridge.service'], check=True)
        print('Installed and enabled for boot; no service started/restarted. Central activation requires the planned release window.')
    elif sys.platform == 'darwin':
        if os.geteuid() == 0:
            raise ValueError('install_launchagent_as_current_user')
        state = Path(spec['state']); target = Path.home()/'Library/LaunchAgents/local.cpa.codex-bridge.plist'
        if state.exists() or target.exists():
            raise ValueError('existing_installation_not_overwritten')
        state.mkdir(mode=0o700, parents=True)
        for name in ('bridge.sb', 'endpoints.json'):
            shutil.copyfile(package/name, state/name)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(package/target.name, target)
        print('LaunchAgent installed for next login; not loaded. Add --codex-sockets to the reviewed central launch command when activating.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('package', type=Path)
    install(parser.parse_args().package.resolve())
