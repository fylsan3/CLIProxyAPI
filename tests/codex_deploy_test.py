"""Deployment rendering checks; never install services or change host firewalls."""
import importlib.util
import json
import plistlib
import sys
import tempfile
import unittest
import os
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'codex_deploy'))
from render import endpoints, nft_rules, render, mac_profile
import install as installer

class DeploymentTests(unittest.TestCase):
    def test_installer_policy_traversable_under_private_umask(self):
        # Run real file creation/copying in a disposable tree. Only root/systemd
        # commands and system paths are substituted; no host service is touched.
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);app=root/'app';(app/'central').mkdir(parents=True)
            (app/'central/codex-bridge-linux-amd64').write_bytes(b'fixture')
            package=root/'package';render(app,package,['127.0.0.1:1080'])
            (root/'etc/systemd/system').mkdir(parents=True)
            (root/'usr/sbin').mkdir(parents=True);(root/'usr/sbin/nft').touch()
            def fixture_path(value):
                p=Path(value)
                return root/str(p).lstrip('/') if str(p).startswith(('/etc/', '/usr/sbin/')) else p
            previous=os.umask(0o022)
            try:
                with patch.object(installer,'Path',fixture_path), patch.object(installer.sys,'platform','linux'), \
                     patch.object(installer.platform,'machine',return_value='x86_64'), \
                     patch.object(installer.os,'geteuid',return_value=0), \
                     patch.object(installer.pwd,'getpwnam',return_value=SimpleNamespace(pw_uid=4001)), \
                     patch.object(installer.subprocess,'run') as command:
                    installer.install(package)
                self.assertEqual((root/'etc/cpa-codex').stat().st_mode & 0o777,0o755)
                self.assertEqual((root/'etc/cpa-codex/endpoints.json').stat().st_mode & 0o777,0o644)
                self.assertFalse(any(any(w in call.args[0] for w in ('start','restart')) for call in command.call_args_list))
            finally:
                os.umask(previous)

    def test_linux_additive_and_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            app=Path(tmp)/'app';(app/'central').mkdir(parents=True)
            (app/'central/codex-bridge-linux-amd64').write_bytes(b'fixture')
            out=Path(tmp)/'package'
            render(app,out,['192.0.2.1:1080','[2001:db8::1]:1081'])
            bridge=(out/'cpa-codex-bridge.service').read_text()
            central=(out/'20-codex.conf').read_text()
            self.assertIn('Requires=cpa-codex-firewall.service',bridge)
            self.assertIn('MemorySwapMax=0',bridge)
            self.assertNotIn('Requires=',central)
            self.assertNotIn('After=',central)
            self.assertNotIn('BindsTo=',central)
            self.assertNotIn('PartOf=',central)
            self.assertIn('ReadOnlyPaths=-/run/cpa-codex',central)
            self.assertNotIn('ExecStart=',central)
            self.assertNotIn('auth-dir',central)
            rules=nft_rules(json.loads((out/'endpoints.json').read_text()),4001)
            self.assertIn('ip daddr 192.0.2.1 tcp dport 1080 accept',rules)
            self.assertIn('ip6 daddr 2001:db8::1 tcp dport 1081 accept',rules)
            self.assertTrue(rules.endswith('meta skuid 4001 reject\n'))
            self.assertNotIn('established',rules)
    def test_bad_endpoints(self):
        for value in ['example.com:1080','127.0.0.1:0','127.0.0.1:65536','127.0.0.1:80; accept']:
            with self.assertRaises(ValueError):endpoints([value])
        self.assertEqual(endpoints(['[::1]:1080','[0:0:0:0:0:0:0:1]:1080']),['[::1]:1080'])
    def test_mac_rejects_remote_policy(self):
        with self.assertRaisesRegex(ValueError,'mac_remote_ip_kernel_policy_not_implemented'):
            mac_profile(['192.0.2.1:1080'],Path('/tmp/sockets'))
    def test_mac_autostart(self):
        with tempfile.TemporaryDirectory() as tmp:
            app=Path(tmp)/'app';(app/'central').mkdir(parents=True)
            (app/'central/codex-bridge').write_bytes(b'fixture')
            out=Path(tmp)/'package'
            render(app,out,['127.0.0.1:1080'],'darwin','arm64',Path(tmp)/'state')
            data=plistlib.loads((out/'local.cpa.codex-bridge.plist').read_bytes())
            self.assertTrue(data['KeepAlive'])
            self.assertIn('/usr/bin/sandbox-exec',data['ProgramArguments'])
            self.assertIn('(deny network*)',(out/'bridge.sb').read_text())
            self.assertNotIn('claude',(out/'bridge.sb').read_text())

if __name__=='__main__':unittest.main()
