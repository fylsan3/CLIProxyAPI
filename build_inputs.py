"""Verify frozen source inputs without consulting the staging checkout."""
import hashlib,json
from pathlib import Path

# Shared by packaging and the merge/upgrade/push review entry. These are
# required review subjects, not an assertion that every field must be equal.
CLAUDE_REQUIRED_CHECKS={
    'model_overrides':{'label':'模型请求 12 项覆盖','files':['src/internal/accountheaders/policy.go','src/cmd/server/offline_header_policy.go','src/internal/runtime/executor/claude_executor_request.go']},
    'oauth_exchange_refresh':{'label':'OAuth 换令牌与刷新请求头','files':['src/internal/accountheaders/policy.go','src/internal/auth/claude/anthropic_auth.go','src/internal/auth/claude/container_auth.go','src/cmd/server/offline_refresh_controller.go']},
    'profile_roles':{'label':'profile、roles 请求头','files':['src/internal/accountheaders/policy.go','src/internal/auth/claude/anthropic_auth.go','src/cmd/server/offline_account_info.go']},
    'usage':{'label':'用量查询请求头','files':['src/internal/accountheaders/policy.go','src/internal/auth/claude/container_account.go','src/cmd/server/offline_account_info.go']},
    'final_transport':{'label':'容器最终发送层及生效条件','files':['src/cmd/server/offline_worker_entry.go','src/cmd/server/offline_header_policy.go','src/internal/util/container_execution_config.go']},
    'cc_version':{'label':'cc_version 版本来源、后缀算法及生成条件','files':['src/internal/accountheaders/policy.go','src/internal/runtime/executor/claude_executor_cloaking.go','src/cmd/server/offline_refresh_controller.go']},
}

def remind_linked_review(root,entry):
    """Always record a review reminder, never claim field verification or edit values."""
    import datetime,uuid
    root=Path(root)
    groups={
        'oauth_headers':['src/internal/accountheaders/policy.go','src/internal/auth/claude/anthropic_auth.go','src/internal/auth/claude/container_auth.go'],
        'go_executor_headers':['src/internal/accountheaders/policy.go','src/cmd/server/offline_header_policy.go'],
        'cc_version':['src/internal/accountheaders/policy.go','src/internal/runtime/executor/claude_executor_cloaking.go'],
    }
    names=sorted({name for files in groups.values() for name in files}|{name for check in CLAUDE_REQUIRED_CHECKS.values() for name in check['files']}|{'overlay-inputs.json','image/account_header_policy.json'})
    inputs={name:hashlib.sha256((root/name).read_bytes()).hexdigest() if (root/name).is_file() else None for name in names}
    record={'schema':2,'entry':entry,'created_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'reminder_triggered':True,'verification_status':'pending','groups':groups,'input_sha256':inputs,
            'mandatory_checks':{key:{**value,'status':'pending'} for key,value in CLAUDE_REQUIRED_CHECKS.items()},
            'note':'构建前输入快照；三项必须同步核对，需变更时同步更新。不是请求实测或发布验收。'}
    folder=root/'evidence/build-reviews';folder.mkdir(parents=True,exist_ok=True)
    path=folder/(uuid.uuid4().hex+'.json');path.write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n')
    print('[打包必查] OAuth 请求头覆盖 / Go 执行器请求头覆盖 / 正文 cc_version 版本覆盖：三项关联，必须同步核对、同步更新。',flush=True)
    print('[待确认] 核对来源、覆盖前后与最终发送值、版本及生成规则、映射和打包产物；独立协议值逐项说明。保留手改值，不自动修改请求。',flush=True)
    print('[合并/升级/推送必检] '+ '；'.join(value['label'] for value in CLAUDE_REQUIRED_CHECKS.values()),flush=True)
    print('[范围] 默认 UA 与最终 UA 分开；正文处理按有效配置判断。逐项记录未变/已变及证据，不能以提醒或旧样本替代核验。',flush=True)
    print('[记录] '+str(path)+'（已提醒；尚未核验，不代表实测通过）',flush=True)
    return record

def verify_source(root):
    source=root/'source'
    manifest=json.loads((root/'source-inputs.json').read_text())
    expected=manifest['files']
    actual={str(p.relative_to(source)):hashlib.sha256(p.read_bytes()).hexdigest()
            for p in source.rglob('*') if p.is_file() and '__pycache__' not in p.parts}
    if actual!=expected:
        changed=sorted(k for k in actual.keys()|expected.keys() if actual.get(k)!=expected.get(k))
        raise ValueError('frozen_source_changed: '+', '.join(changed[:8]))
    for name in manifest.get('retained_baselines',[]):
        baseline=(root/name).resolve()
        if not baseline.is_relative_to((root/'baselines').resolve()):
            raise ValueError('invalid_baseline_path')
        verify_baseline(baseline)
    mapping=json.loads((root/'overlay-inputs.json').read_text())
    for name,target in mapping.items():
        if Path(name).is_absolute() or '..' in Path(name).parts:
            raise ValueError('invalid_source_mapping')
        path=(root/target).resolve()
        if not path.is_relative_to((root/'src').resolve()) or not path.is_file():
            raise ValueError('external_overlay_input')
    return len(actual)

def verify_baseline(root):
    expected=json.loads((root/'source-inputs.json').read_text())['files']
    actual={str(p.relative_to(root/'source')):hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (root/'source').rglob('*') if p.is_file() and '__pycache__' not in p.parts}
    if actual!=expected:raise ValueError('retained_baseline_changed: '+str(root))

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description='生成本次必检清单和输入摘要；不合并、不升级、不推送、不调用账号。')
    parser.add_argument('--review-entry',required=True,choices=['merge','upgrade','push'])
    args=parser.parse_args()
    remind_linked_review(Path(__file__).resolve().parent,args.review_entry)
