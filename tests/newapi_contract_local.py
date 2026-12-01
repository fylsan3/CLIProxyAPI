"""Run candidate NewAPI + CPA against a loopback-only fictional account controller.
No Docker, saved credentials, production service or provider endpoint is used.
Usage: python3 tests/newapi_contract_local.py --cpa BIN --newapi BIN
"""
import argparse
import copy
import datetime
import http.server
import json
import os
from pathlib import Path
import secrets
import socket
import socketserver
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request


def port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--cpa', type=Path, required=True)
    parser.add_argument('--newapi', type=Path, required=True)
    args = parser.parse_args()
    root = Path(tempfile.mkdtemp(prefix='cpa-contract-', dir='/private/tmp' if Path('/private/tmp').exists() else None))
    stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
    future = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=8)).isoformat()
    usage = {'five_hour': {'utilization': 23, 'resets_at': future}, 'seven_day': {'utilization': 41, 'resets_at': future}}
    state = {'authorized': True, 'refresh_due': False, 'refreshing': False, 'subscription': {'subscription_type': 'ultra', 'access_token': 'must-not-leak'}, 'last_refresh': stamp, 'expires': future, 'renewal_state': 'idle', 'requires_sign_in': False, 'account_observation': {'usage': {'observed_at': stamp, 'values': usage}}, 'access_token': 'must-not-leak'}
    projects = [{'slug': name, 'label': name, 'identity': {'email': name+'@example.invalid'}, 'models': ['test-project-shared'], 'ready': True, 'routing': {'disabled': False, 'weight': 1, 'priority': 0}, 'state': copy.deepcopy(state)} for name in ('fictional-a', 'fictional-b')]
    events = []
    modes = {'fail_list': False, 'slow': False}
    lock = threading.Lock()

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))) or b'{}')
            with lock:
                events.append({'path': self.path, 'action': body.get('action'), 'slug': body.get('slug'), 'account': self.headers.get('X-Offline-Project')})
            code = 200
            if self.path == '/admin/list':
                if modes['slow']:
                    time.sleep(2.2)  # CPA reads twice; exceeds the old 4-second NewAPI poll limit.
                code, value = (503, {'error': 'fictional controller offline'}) if modes['fail_list'] else (200, {'projects': projects})
            elif self.path == '/admin/route-update':
                project = next(p for p in projects if p['slug'] == body['slug'])
                project['routing'].update(body['changes'])
                value = {'ok': True}
            elif self.path == '/admin/ui-action' and body.get('action') == 'account-update':
                project = next(p for p in projects if p['slug'] == body['slug'])
                project['state']['account_observation']['usage']['values']['five_hour']['utilization'] = 29
                value = {'ok': True, 'account_observation': project['state']['account_observation']}
            elif self.path == '/v1/messages':
                value = {'id': 'msg_fictional', 'type': 'message', 'role': 'assistant', 'model': 'test-project-shared', 'content': [{'type': 'text', 'text': 'FICTIONAL_OK'}], 'stop_reason': 'end_turn', 'stop_sequence': None, 'usage': {'input_tokens': 11, 'output_tokens': 7}}
            else:
                code, value = 400, {'error': 'unexpected fictional controller operation'}
            payload = json.dumps(value).encode()
            self.send_response(code)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    class UnixServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
        daemon_threads = True

    sockpath = root / 'control.sock'
    server = UnixServer(str(sockpath), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    cpa_port, newapi_port = port(), port()
    key = secrets.token_hex(24)
    (root/'auth-empty').mkdir()
    cfg = {'host': '127.0.0.1', 'port': cpa_port, 'auth-dir': str(root/'auth-empty'), 'api-keys': [key], 'remote-management': {'secret-key': key, 'disable-control-panel': True}, 'request-log': False, 'usage-statistics-enabled': True, 'routing': {'strategy': 'round-robin'}}
    (root/'config.json').write_text(json.dumps(cfg))
    children = []
    handles = []
    headers = {'Content-Type': 'application/json'}
    base = 'http://127.0.0.1:'+str(newapi_port)
    def call(path, body=None):
        request = urllib.request.Request(base+path, data=json.dumps(body).encode() if body is not None else None, headers=headers)
        with urllib.request.urlopen(request, timeout=40) as response:
            result = json.load(response)
        assert result.get('success'), (path, result)
        return result.get('data')
    def wait_for(check, timeout=20):
        end = time.monotonic()+timeout
        while time.monotonic()<end:
            result = check()
            if result:
                return result
            time.sleep(.3)
        raise AssertionError('condition timed out')
    try:
        for name, command, extra in (
            ('cpa', [str(args.cpa.resolve()), '-config', str(root/'config.json'), '-local-model'], {'CPA_CONTAINER_ROUTING': '1', 'CPA_CONTAINER_SOCKET': str(sockpath)}),
            ('newapi', [str(args.newapi.resolve()), '--log-dir', str(root/'newapi-logs')], {'PORT': str(newapi_port), 'SESSION_SECRET': secrets.token_hex(32), 'SQLITE_PATH': str(root/'newapi.db')+'?_pragma=busy_timeout(30000)&_pragma=journal_mode(WAL)&_txlock=immediate'}),
        ):
            log = (root/(name+'.log')).open('wb'); handles.append(log)
            children.append(subprocess.Popen(command, cwd=root, env={**os.environ, **extra}, stdout=log, stderr=log))
        for _ in range(150):
            try:
                call('/api/setup'); break
            except (OSError, AssertionError):
                time.sleep(.2)
        else:
            raise AssertionError('NewAPI startup failed')
        password = secrets.token_hex(18)+'A!'
        call('/api/setup', {'username': 'fixture', 'password': password, 'confirmPassword': password, 'SelfUseModeEnabled': True})
        login = call('/api/user/login', {'username': 'fixture', 'password': password})
        headers['Authorization'] = 'Bearer '+login['access_token']
        instance = call('/api/subscription-accounts/instances', {'name': 'Fictional CPA', 'base_url': 'http://127.0.0.1:'+str(cpa_port), 'secret': key, 'usage_collect_enabled': True})
        instance_id = instance['id']
        ref = {'instance_id': instance_id, 'name': 'fictional-a'}
        call('/api/subscription-accounts/sync', {})
        def overview(): return call('/api/subscription-accounts/')
        def account(): return next(a for a in overview()['accounts'] if a['name']=='fictional-a')
        accounts = overview()['accounts']
        assert len(accounts)==2
        assert all(a['plan_type']=='plan_ultra' for a in accounts), accounts
        assert all(a['credential']['access_token_expires_at']==future for a in accounts)
        assert 'must-not-leak' not in json.dumps(accounts)
        assert account()['usage']['five_hour']['utilization']==23
        models = call('/api/subscription-accounts/account/models?instance_id='+str(instance_id)+'&name=fictional-a')
        assert any(m['id']=='test-project-shared' for m in models), models
        call('/api/subscription-accounts/account/status', {**ref, 'disabled': True})
        call('/api/subscription-accounts/sync', {})
        assert account()['credential']['disabled'] is True
        assert next(a for a in overview()['accounts'] if a['name']=='fictional-b')['credential']['disabled'] is False
        call('/api/subscription-accounts/account/status', {**ref, 'disabled': False})
        receipt = call('/api/subscription-accounts/account/refresh', ref)
        assert receipt['usage']['five_hour']['utilization']==29, receipt
        assert sum(e['action']=='account-update' for e in events)==1
        modes['fail_list'] = True
        wait_for(lambda: overview()['instances'][0].get('credential_sync', {}).get('error'))
        assert len(overview()['accounts'])==2
        assert account()['usage']['five_hour']['utilization']==29
        modes['fail_list'] = False
        modes['slow'] = True
        wait_for(lambda: not overview()['instances'][0].get('credential_sync', {}).get('error'), timeout=25)
        assert len(overview()['accounts'])==2
        modes['slow'] = False
        assert not any(e['path'].startswith('/v1/') or 'refresh-' in e['path'] for e in events)
        call('/api/channel/', {'mode': 'single', 'channel': {'name': 'Fictional CPA', 'type': 14, 'key': key, 'base_url': 'http://127.0.0.1:'+str(cpa_port), 'models': 'test-project-shared', 'group': 'default', 'status': 1, 'auto_ban': 0}})
        call('/api/token/', {'name': 'fixture', 'expired_time': -1, 'unlimited_quota': True, 'group': 'default'})
        token = call('/api/token/')['items'][0]
        api_key = call('/api/token/'+str(token['id'])+'/key', {})['key']
        request = urllib.request.Request(base+'/v1/messages', data=json.dumps({'model': 'test-project-shared', 'max_tokens': 16, 'messages': [{'role': 'user', 'content': 'fictional integration probe'}]}).encode(), headers={'Content-Type': 'application/json', 'Authorization': 'Bearer '+api_key, 'Anthropic-Version': '2023-06-01'})
        with urllib.request.urlopen(request, timeout=30) as response:
            reply = json.load(response)
        assert reply['content'][0]['text'] == 'FICTIONAL_OK', reply
        def collected():
            stats = call('/api/subscription-accounts/stats?days=7')
            return stats if any(a.get('requests', 0)>0 for a in stats.get('accounts', [])) else None
        stats = wait_for(collected)
        (root/'fictional-stats.json').write_text(json.dumps(stats, indent=2))

        print(json.dumps({'passed': ['two-account-list', 'saved-tier', 'expiry', 'secret-exclusion', 'cached-quota', 'model-list', 'disable-enable-isolation', 'one-manual-refresh', 'sync-failure-visible-cache-retained', 'slow-background-recovery', 'newapi-to-cpa-fictional-reply', 'usage-queue-account-association'], 'real_accounts': False, 'production_changed': False, 'artifacts': str(root)}, ensure_ascii=False, indent=2))
    finally:
        for child in reversed(children):
            child.terminate()
            try: child.wait(10)
            except subprocess.TimeoutExpired: child.kill(); child.wait()
        for handle in handles: handle.close()
        server.shutdown(); server.server_close()
        print('Local test logs:', root)

if __name__ == '__main__':
    main()
