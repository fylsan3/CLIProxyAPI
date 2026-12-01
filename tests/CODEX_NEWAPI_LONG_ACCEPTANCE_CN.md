# Codex / NewAPI 联调验收结果

2026-12-02（Asia/Tokyo）；虚构账号，未修改生产，未调用真实模型。

离线长链路验收：通过。

| 路径 | 场景 | 结果 | 耗时（秒） |
| --- | --- | --- | ---: |
| direct | codex-ws-silent | passed | 3605.064 |
| newapi | ordinary | passed | 0.01 |
| newapi | delayed-headers | passed | 3605.079 |
| newapi | stream-silent | passed | 3605.09 |
| newapi | websocket-silent | passed | 3605.137 |
| newapi | cancel | passed | — |
| newapi | 429-error | passed | — |

| 测试容器范围 | 内核内存峰值 | 末次内存 | 平均 CPU（单核） |
| --- | ---: | ---: | ---: |
| CPA + Codex 桥接 + 模拟服务 | 50.5 MiB | 46.9 MiB | 0.34% |
| NewAPI + CPA + Codex 桥接 + 模拟服务 | 117.0 MiB | 86.1 MiB | 0.72% |

第一组末次内存在回复结束后约两分钟采样；第二组末次采样靠近任务结束，没有额外测两分钟回落。均无 OOM。第一组是单个静默长请求，第二组是三个并行长请求，包含模拟及采样进程；不是每账号预算、容量上限或目标服务器性能。CPU 100% 表示占满一个逻辑核。

目标机独立回环 Nginx 的配置语法、HTTP 正文保留、WebSocket 升级和帧转发通过。生产 1343 尚未应用专用 WS location；NewAPI 3900 秒环境参数尚未应用。

临时容器清理：{"cpa-long-1796138530-central": true, "cpa-newapi-codex-1796141000": true}。

汇总器已修复单 Codex 角色缺少 Claude 记录及相对路径解析问题；用既有单角色和双角色记录回归，没有重跑已通过的模型链路。

真实 Codex 验收按用户要求暂不登录、不调用。下一步为选择账号/SOCKS、独立真实验收，以及正式排空切换；本轮不自动发布。

详见 [机器结果](fixtures/codex-newapi-long/result.json) 与 [目标切换清单](../codex_deploy/TARGET_20261202_CN.md)。
