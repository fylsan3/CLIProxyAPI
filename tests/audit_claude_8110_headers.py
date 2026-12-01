"""Read-only effective-source comparison against the pre-8.1.10 baseline.

Does not contact accounts or change the policy. Historical mock captures are
explicitly labelled as such, not presented as this run's production traffic.
"""
import difflib
import hashlib
import json
from pathlib import Path
import re
import subprocess

R = Path(__file__).resolve().parents[1]
BASE = '4be7572f44abd6bb623c37f3e5b6ff21a352abe6'
OUT = R/'tests/fixtures/claude-8110-header-audit'
OUT.mkdir(parents=True, exist_ok=True)


def git(*args):
    return subprocess.check_output(['git', *args], cwd=R).decode()


oldmap = json.loads(git('show', BASE+':overlay-inputs.json'))
newmap = json.loads((R/'overlay-inputs.json').read_text())


def source(target, old=False):
    mapping = oldmap if old else newmap
    path = mapping.get(target, 'source/'+target)
    return git('show', BASE+':'+path) if old else (R/path).read_text()


targets = sorted(t for t in set(oldmap)|set(newmap) if any(k in t for k in (
    'internal/accountheaders/', 'internal/auth/claude/', 'internal/runtime/executor/claude_',
    'offline_header_policy', 'offline_account_info', 'offline_refresh_controller',
    'offline_worker_entry', 'sdk/auth/claude', 'sdk/api/handlers/claude/')) and not t.endswith('_test.go'))
targets += ['internal/runtime/executor/helps/proxy_helpers.go', 'internal/runtime/executor/helps/claude_input_tokens.go']
records = []
for target in targets:
    before, after = source(target, True), source(target)
    record = {'target': target, 'before_path': oldmap.get(target, 'source/'+target),
        'after_path': newmap.get(target, 'source/'+target), 'unchanged': before == after,
        'before_sha256': hashlib.sha256(before.encode()).hexdigest(),
        'after_sha256': hashlib.sha256(after.encode()).hexdigest()}
    if before != after:
        name = target.replace('/', '_')+'.diff'
        (OUT/name).write_text(''.join(difflib.unified_diff(before.splitlines(True), after.splitlines(True),
            fromfile=BASE+':'+record['before_path'], tofile=record['after_path'])))
        record['diff'] = name
    records.append(record)

policy_target = 'internal/accountheaders/policy.go'
policy_before, policy_after = source(policy_target, True), source(policy_target)
assert policy_before == policy_after, 'account header policy changed'
raw = re.search(r'const PolicyJSON = `(.*?)`', policy_after, re.S).group(1)
policy = json.loads(raw)


def resolve(name):
    item = policy['profiles'][name]
    result = resolve(item['extends']) if 'extends' in item else {}
    result = json.loads(json.dumps(result))
    result.setdefault('set', {}).update(item.get('set', {}))
    for k in ('delete', 'close'):
        if k in item:
            result[k] = item[k]
    return result


# The native request file has an advisor helper refactor above the header
# functions. Verify the complete header implementation suffix, not file names.
marker = 'func copyClaudeCallerFingerprintHeaders('
request_target = 'internal/runtime/executor/claude_executor_request.go'
assert source(request_target, True).split(marker, 1)[1] == source(request_target).split(marker, 1)[1]

capture_path = R/'tests/fixtures/upgrade-8110/worker-wire.json'
capture = json.loads(capture_path.read_text())
report = {'baseline_commit': BASE, 'candidate_commit': git('rev-parse', 'HEAD').strip(),
    'production_changed': False, 'real_accounts_used': False, 'new_network_requests': False,
    'policy_sha256': hashlib.sha256(raw.encode()).hexdigest(),
    'policy_unchanged': True, 'native_header_functions_unchanged': True,
    'profiles': {k: resolve(k) for k in policy['profiles']},
    'client_version': policy['variables']['client_version'], 'files': records,
    'historical_capture': {'path': str(capture_path.relative_to(R)),
        'sha256': hashlib.sha256(capture_path.read_bytes()).hexdigest(),
        'coverage': capture['coverage'], 'not_a_new_capture': True},
    'notes': [
        'Model 12-field overrides, OAuth/token/refresh/profile/roles/usage policy and final sender unchanged.',
        'cc_version base remains the shared client_version; suffix generation unchanged.',
        'Advisor tool detection/system layout and non-Claude routing changed; this is not a claim all Claude-adjacent code is identical.',
        'Native model fallback may include the CPA build version when no final container override applies; prior capture deliberately fixes buildinfo.Version to 8.1.1.',
        'Native usage and container-final usage have distinct pre-existing profiles; do not conflate the paths.',
        'No latest official Claude Code comparison or production packet capture was performed in this read-only upgrade audit.'
    ]}
(OUT/'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
print(json.dumps({'files': len(records), 'unchanged': sum(x['unchanged'] for x in records),
    'policy_unchanged': True, 'native_header_functions_unchanged': True, 'client_version': report['client_version']}, ensure_ascii=False))
