# 目标 Linux AMD64 隔离验收

2026-12-02（Asia/Tokyo）。未调用真实账号；未替换宿主机正式服务。

使用本轮已构建的同一中央 AMD64 产物及原桥接器，在目标服务器临时容器实际运行；容器不联网、不发布端口、不挂载任何生产目录或 Docker socket，最多半核、768 MiB、256 个进程。测试使用拷贝的 NewAPI 已发布程序与独立虚构数据库。

| 场景 | 结果 | 耗时（秒） |
| --- | --- | ---: |
| ordinary | passed | 0.081 |
| delayed-headers | passed | 6.499 |
| stream-silent | passed | 6.728 |
| websocket-silent | passed | 6.797 |
| cancel | passed | — |
| 429-error | passed | — |

观测到的测试容器内存峰值 132.82 MiB，包含 NewAPI、中央、桥接和模拟/采样进程。只是短时可运行性检查，不代表真实负载容量。

测试前后 CPA 中央、账号控制器和 NewAPI 主进程 PID 一致；原有两只 Claude 容器 ID 与启动时间一致。临时容器已删除，模拟测试文件保存在受控证据目录。

该项补齐目标主机架构/依赖/运行联调检查，没有安装宿主机正式 systemd 服务，也没有做真实授权。此前独立 AMD64 系统级自启/重启检查保持原结果；目标机正式接入需维护窗口。

本轮没有重复一小时测试，直接复用已通过且产物摘要一致的长测。下一步仍是最小真实 Codex 验收和排空切换；用户暂不登录时维持独立候选，现有 Claude 不动。

证据：[结果与产物摘要](../tests/fixtures/codex-target-amd64/result.json)。
