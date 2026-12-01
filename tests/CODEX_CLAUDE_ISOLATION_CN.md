# Claude 独立路径与桥接故障验收

2026-12-01（Asia/Tokyo），candidate3 的增量验收。用户明确准则：共享桥接器只服务非 Claude 通道，Claude 始终使用自己的账号容器。

## 修正

移除生成的中央附加配置中 `After=cpa-codex-bridge.service`，保留 `Wants`。之前虽然没有强依赖，仍可能等待桥接启动及其网络准备；现在中央不因这项排序关系等待桥接。桥接器自身仍必须等待专用防火墙成功。

原版 CPA 没有本项目新增桥接服务，所以这是新增安装配置的修正，不是修改原版账号选择、重试、刷新、冷却或请求头。没有改 Go 源码、现有编译二进制、账号容器或生产配置。

## 实测范围

用现有中央与桥接二进制，在 `--network none` 的 Linux ARM64 临时容器中运行。所有 OAuth、SOCKS、模型回复均为虚构。Claude 后端由独立 Unix socket 上的模拟容器控制器提供，不使用真实 Claude 账号容器。中央仍运行原来的禁止主动 TCP/UDP 出站限制。

| 场景 | 结果 |
| --- | --- |
| 不启动桥接器，先启动中央并调用 Claude | HTTP 200；无桥接或模拟上游请求 |
| Codex 代理停用 | Codex 失败且未直连；Claude 继续通过模拟容器通道回复 |
| 冻结桥接器进程 | Claude 新请求成功 |
| Claude 流式回复期间冻结并强制结束桥接器 | 两段文本和 `message_stop` 正常到达客户端 |
| 桥接器崩溃 | Codex 请求失败，无模拟上游新增模型调用；Claude 正常 |
| 桥接器因损坏的策略文件启动失败 | Claude 正常 |
| 重启桥接器并按原生管理接口清理虚构账号冷却 | Codex 新请求恢复；Claude 正常，无中央重启 |
| 请求桥接器连接 api.anthropic.com / claude.ai | 均被拒绝，未进入 SOCKS |

各阶段 Claude 请求标记只出现在模拟容器控制器回执中，没有出现在 Codex 上游请求中。中央进程编号全程一致。测试包含 8 项隔离检查，另有 2 项授权与代理设置步骤；没有重跑全部旧回归。

安装配置的 4 项本地检查通过，包括中央没有桥接启动排序/强依赖。以上进程级证据不能替代宿主机 systemd 冷启动与整机重启验收，也不能证明共用中央完全没有 CPU/内存故障域。

证据：[fixtures/codex-claude-isolation/result.json](fixtures/codex-claude-isolation/result.json)。复现入口：`tests/run_codex_bridge_e2e.py --isolation`，只使用隔离临时容器。

下一步按 [目标验收与回滚清单](../codex_deploy/RELEASE_CHECKLIST_CN.md) 准备独立 Linux AMD64 验收。保留一小时任务、Mac 公网策略、浏览器流程、重置卡及请求头重复覆盖待办；本轮未发布。
