"""Render an additive, opt-in bridge package; never touch running services."""
import argparse
import hashlib
import ipaddress
import json
import plistlib
import re
from pathlib import Path


def endpoints(values):
    result = []
    for value in values:
        host, port = value.rsplit(':', 1)
        ip = ipaddress.ip_address(host.strip('[]'))
        if not port.isdecimal() or not 1 <= int(port) <= 65535:
            raise ValueError('invalid_socks_port')
        result.append(('['+str(ip)+']' if ip.version == 6 else str(ip))+':'+str(int(port)))
    if len(set(result)) > 128:
        raise ValueError('too_many_endpoints')
    return sorted(set(result))


def nft_rules(values, uid):
    if type(uid) is not int or uid <= 0:
        raise ValueError('dedicated_nonroot_uid_required')
    rules = ['add table inet cpa_codex', 'flush table inet cpa_codex',
             'add chain inet cpa_codex output { type filter hook output priority 0; policy accept; }']
    for endpoint in endpoints(values):
        host, port = endpoint.rsplit(':', 1)
        ip = ipaddress.ip_address(host.strip('[]'))
        rules.append(f'add rule inet cpa_codex output meta skuid {uid} {"ip6" if ip.version == 6 else "ip"} daddr {ip} tcp dport {port} accept')
    # No established-connection exception: changed policy revokes old endpoints.
    rules.append(f'add rule inet cpa_codex output meta skuid {uid} reject')
    return '\n'.join(rules)+'\n'


def mac_profile(values, sockets, private_paths=()):
    sockets = Path(sockets).resolve()
    rules = ['(version 1)', '(allow default)', '(deny network*)']
    for endpoint in endpoints(values):
        host, port = endpoint.rsplit(':', 1)
        # Apple's sandbox parser accepts only localhost or wildcard hosts.
        # Never silently replace a remote IP allowlist with an any-host rule.
        if host.strip('[]') not in ('127.0.0.1', '::1'):
            raise ValueError('mac_remote_ip_kernel_policy_not_implemented')
        rules.append('(allow network-outbound (remote tcp '+json.dumps('localhost:'+port)+'))')
    rules.append('(allow network-bind (subpath '+json.dumps(str(sockets))+'))')
    rules.append('(allow network-inbound (local unix-socket (subpath '+json.dumps(str(sockets))+')))')
    for path in private_paths:
        rules.append('(deny file-read* file-write* (subpath '+json.dumps(str(path))+'))')
    return '\n'.join(rules)


def render(app, out, values, platform='linux', arch='amd64', state=None):
    app = Path(app)
    if not app.is_absolute() or '..' in app.parts:
        raise ValueError('absolute_install_path_required')
    if platform == 'linux' and not re.fullmatch(r'/[A-Za-z0-9_./-]+', str(app)):
        raise ValueError('simple_linux_install_path_required')
    if arch not in ('arm64', 'amd64'):
        raise ValueError('unsupported_architecture')
    values = endpoints(values)
    out = Path(out); out.mkdir(parents=True, exist_ok=False, mode=0o700)
    (out/'endpoints.json').write_text(json.dumps(values, indent=2)+'\n')
    binary = app/'central'/('codex-bridge-linux-'+arch if platform == 'linux' else 'codex-bridge')
    if not binary.is_file():
        raise ValueError('build_bridge_first')
    spec = {'platform': platform, 'architecture': arch, 'binary': str(binary),
            'binary_sha256': hashlib.sha256(binary.read_bytes()).hexdigest(),
            'installed': False, 'endpoints': values}
    if platform == 'linux':
        (out/'cpa-codex-firewall.service').write_text('''[Unit]
Description=Codex SOCKS-only firewall
Before=cpa-codex-bridge.service
After=local-fs.target
[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/sbin/nft -f /etc/cpa-codex/egress.nft
# Deliberately retain the deny rules when this unit is stopped.
''')
        (out/'cpa-codex-bridge.service').write_text(f'''[Unit]
Description=Independent Codex SOCKS bridge
Requires=cpa-codex-firewall.service
After=cpa-codex-firewall.service network-online.target
Wants=network-online.target
RequiresMountsFor=/var/lib/cpa-codex-bridge
[Service]
Type=simple
User=cpa-codex-bridge
Group=cpa-codex
StateDirectory=cpa-codex-bridge
StateDirectoryMode=0700
RuntimeDirectory=cpa-codex
RuntimeDirectoryMode=0750
ExecStart={binary} -state-dir /var/lib/cpa-codex-bridge -socket-dir /run/cpa-codex -socket-group cpa-codex -egress-policy /etc/cpa-codex/endpoints.json
Restart=on-failure
RestartSec=3
UMask=0077
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictSUIDSGID=yes
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
CapabilityBoundingSet=
InaccessiblePaths=-/var/lib/cpa-central -/var/lib/cpa-broker -/run/docker.sock -/var/run/docker.sock
MemoryHigh=96M
MemoryMax=160M
TasksMax=64
CPUQuota=50%
LimitNOFILE=512
TimeoutStopSec=3700
[Install]
WantedBy=multi-user.target
''')
        # Wants, not Requires: bridge failure must not stop the Claude dispatcher.
        (out/'20-codex.conf').write_text('''[Unit]
Wants=cpa-codex-bridge.service
After=cpa-codex-bridge.service
[Service]
SupplementaryGroups=cpa-codex
Environment=CPA_CODEX_EGRESS_DIR=/run/cpa-codex
ReadOnlyPaths=-/run/cpa-codex
''')
    elif platform == 'darwin':
        if state is None or not Path(state).is_absolute():
            raise ValueError('absolute_private_state_required')
        state = Path(state)
        sockets = state/'sockets'
        (out/'bridge.sb').write_text(mac_profile(values, sockets))
        spec['state'] = str(state)
        config = {'Label': 'local.cpa.codex-bridge', 'ProgramArguments': ['/usr/bin/sandbox-exec', '-f', str(state/'bridge.sb'), str(binary), '-state-dir', str(state/'private'), '-socket-dir', str(sockets), '-egress-policy', str(state/'endpoints.json')],
                  'RunAtLoad': True, 'KeepAlive': True, 'ThrottleInterval': 3,
                  'StandardOutPath': str(state/'bridge.log'), 'StandardErrorPath': str(state/'bridge.log'),
                  'EnvironmentVariables': {'GOMEMLIMIT': '96MiB', 'GOMAXPROCS': '1'}, 'SoftResourceLimits': {'NumberOfFiles': 512}}
        (out/'local.cpa.codex-bridge.plist').write_bytes(plistlib.dumps(config))
    else:
        raise ValueError('unsupported_platform')
    (out/'manifest.json').write_text(json.dumps(spec, indent=2)+'\n')
    return spec


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--app', required=True, type=Path)
    p.add_argument('--output', required=True, type=Path)
    p.add_argument('--endpoint', action='append', default=[])
    p.add_argument('--platform', choices=['linux', 'darwin'], default='linux')
    p.add_argument('--arch', choices=['arm64', 'amd64'], default='amd64')
    p.add_argument('--state', type=Path)
    a = p.parse_args(); render(a.app, a.output, a.endpoint, a.platform, a.arch, a.state)
