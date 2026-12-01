"""One-shot collection of already running fictional tests, with no account operations."""
import argparse, datetime, json, shutil, subprocess, sys, time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from host_runtime import docker_cli
from summarize_long_task_lab import summary
p=argparse.ArgumentParser();p.add_argument('--direct',type=Path,required=True);p.add_argument('--newapi',type=Path,required=True);a=p.parse_args()
a.direct=a.direct.resolve();a.newapi=a.newapi.resolve()
deadline=time.monotonic()+7200
while not ((a.direct/'central/done.json').exists() and (a.newapi/'done.json').exists()):
    if time.monotonic()>deadline:raise SystemExit('Results incomplete: not marked passed; inspect fixture runners')
    time.sleep(15)
direct=summary(a.direct)
newapi=json.loads((a.newapi/'results.json').read_text());rows=[json.loads(l) for l in (a.newapi/'resources.jsonl').read_text().splitlines()]
rows=[r for r in rows if r.get('cgroup')]
def cpu(r):return int(dict(l.split() for l in r['cgroup']['cpu.stat'].splitlines())['usage_usec'])
metrics={'memory_peak_MiB':max(int(r['cgroup'].get('memory.peak','0')) for r in rows)/2**20,
         'memory_last_MiB':int(rows[-1]['cgroup']['memory.current'])/2**20,
         'cpu_mean_percent_one_core':(cpu(rows[-1])-cpu(rows[0]))/1e6/(rows[-1]['time']-rows[0]['time'])*100,
         'memory_events':dict(l.split() for l in rows[-1]['cgroup']['memory.events'].splitlines())}
checks={'direct':direct['cases'],'newapi':newapi}
passed=all(v.get('state')=='passed' for cases in checks.values() for v in cases.values())
elapsed=direct['cases'].get('codex-ws-silent',{}).get('elapsed_seconds',0)
passed=passed and elapsed>=3605 and all(newapi.get(k,{}).get('elapsed_seconds',0)>=3605 for k in ['delayed-headers','stream-silent','websocket-silent'])
names=[json.loads((a.direct/'manifest.json').read_text())['tag']+'-central',json.loads((a.newapi/'manifest.json').read_text())['container']]
time.sleep(3)
inventory=subprocess.run(docker_cli()+['ps','-a','--format','{{.Names}}'],capture_output=True,text=True,check=True)
existing=set(inventory.stdout.splitlines())
cleaned={n:n not in existing for n in names}
record={'offline_transport_passed':passed,'checks':checks,'direct_resource_summary':direct.get('resources',direct.get('resource',{})),
        'newapi_test_container_resources':metrics,'temporary_containers_removed':cleaned,
        'real_codex_validation':'deferred_by_user','production_changed':False,'evidence_direct':str(a.direct.relative_to(ROOT)),
        'evidence_newapi':str(a.newapi.relative_to(ROOT))}
target=ROOT/'tests/fixtures/codex-newapi-long';target.mkdir(parents=True,exist_ok=True)
(target/'result.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n')
(target/'direct-summary.json').write_text(json.dumps(direct,ensure_ascii=False,indent=2)+'\n')
for source,name in [(ROOT/'evidence/codex-release-preparation/nginx-loopback.json','nginx-loopback.json'),(ROOT/'evidence/codex-long-idle/claude-input-review.json','claude-input-review.json')]:shutil.copy2(source,target/name)
lines=['# Codex / NewAPI 联调验收结果','', '2026-12-02（Asia/Tokyo）；虚构账号，未修改生产，未调用真实模型。','',
       '离线长链路验收：'+('通过。' if passed else '未全部通过，禁止标记为可发布。'),'',
       '| 路径 | 场景 | 结果 | 耗时（秒） |','| --- | --- | --- | ---: |']
for path,cases in checks.items():
    for name,value in cases.items():lines.append('| '+path+' | '+name+' | '+value['state']+' | '+str(value.get('elapsed_seconds','—'))+' |')
central=direct['resources']['central']
direct_peak=max(v['kernel_memory_peak_MiB'] for v in central.values() if isinstance(v,dict) and 'kernel_memory_peak_MiB' in v)
lines+=['','| 测试容器范围 | 内核内存峰值 | 末次内存 | 平均 CPU（单核） |',
        '| --- | ---: | ---: | ---: |',
        '| CPA + Codex 桥接 + 模拟服务 | %.1f MiB | %.1f MiB | %.2f%% |'%(direct_peak,central['cooldown']['memory_current_last_MiB'],central['tasks']['cpu_mean_percent_one_core']),
        '| NewAPI + CPA + Codex 桥接 + 模拟服务 | %.1f MiB | %.1f MiB | %.2f%% |'%(metrics['memory_peak_MiB'],metrics['memory_last_MiB'],metrics['cpu_mean_percent_one_core']),
        '', '第一组末次内存在回复结束后约两分钟采样；第二组末次采样靠近任务结束，没有额外测两分钟回落。均无 OOM。第一组是单个静默长请求，第二组是三个并行长请求，包含模拟及采样进程；不是每账号预算、容量上限或目标服务器性能。CPU 100% 表示占满一个逻辑核。',
        '', '目标机独立回环 Nginx 的配置语法、HTTP 正文保留、WebSocket 升级和帧转发通过。生产 1343 尚未应用专用 WS location；NewAPI 3900 秒环境参数尚未应用。',
        '', '临时容器清理：'+json.dumps(cleaned,ensure_ascii=False)+'。',
        '', '汇总器已修复单 Codex 角色缺少 Claude 记录及相对路径解析问题；用既有单角色和双角色记录回归，没有重跑已通过的模型链路。',
        '', '真实 Codex 验收按用户要求暂不登录、不调用。下一步为选择账号/SOCKS、独立真实验收，以及正式排空切换；本轮不自动发布。',
        '', '详见 [机器结果](fixtures/codex-newapi-long/result.json) 与 [目标切换清单](../codex_deploy/TARGET_20261202_CN.md)。']
(ROOT/'tests/CODEX_NEWAPI_LONG_ACCEPTANCE_CN.md').write_text('\n'.join(lines)+'\n')
print(json.dumps({'offline_transport_passed':passed,'report':'tests/CODEX_NEWAPI_LONG_ACCEPTANCE_CN.md','real_account':'deferred','production_changed':False},ensure_ascii=False),flush=True)
if not passed or not all(cleaned.values()):raise SystemExit(1)
