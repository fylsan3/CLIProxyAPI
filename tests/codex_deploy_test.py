"""Deployment rendering checks; never install services or change host firewalls."""
import importlib.util
import json
import plistlib
import sys
import tempfile
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'codex_deploy'))
from render import endpoints, nft_rules, render, mac_profile

class DeploymentTests(unittest.TestCase):
    def test_linux_additive_and_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            app=Path(tmp)/'app';(app/'central').mkdir(parents=True)
            (app/'central/codex-bridge-linux-amd64').write_bytes(b'fixture')
            out=Path(tmp)/'package'
            render(app,out,['192.0.2.1:1080','[2001:db8::1]:1081'])
            bridge=(out/'cpa-codex-bridge.service').read_text()
            central=(out/'20-codex.conf').read_text()
            self.assertIn('Requires=cpa-codex-firewall.service',bridge)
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
