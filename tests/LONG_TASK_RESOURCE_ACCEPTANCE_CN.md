# Claude / Codex 并行一小时任务与资源记录

2026-12-01，Asia/Tokyo。实际任务于 22:40 开始，23:40 完成，随后观察两分钟资源回收。候选 `8.1.10-codex-candidate3`，源码基准 `8bf98128c9c408e274daaa157d6edec7c4f098a3`。

**结论：8 个场景中 7 个完成 3605 秒并收到结束事件/完整响应；Codex 完全静默 WebSocket 在 300.078 秒断开，未满足一小时。** 未改生产、现有账号或 NewAPI 服务；无真实账号和真实模型调用。测试容器已删除。

## 测试对象与范围

- Mac M4 Pro，24 GiB 主机内存；本地 Docker Linux ARM64 环境，2 vCPU、约 2.83 GiB 内存。不是 AMD64 仿真性能结果，也不是目标服务器的容量结论。
- 两个临时 Ubuntu 容器，均为 `network=none`，不发布端口、不挂载账号数据，每个限制 1 GiB / 2 CPU / 256 个进程。浏览器、远程桌面、Claude Code 客户端均未启动。
- Claude：实际中央 CPA → 实际 broker 模型收发处理器 → Docker 固定调用进程 → 实际 Go worker → 实际 Go 网络管理器 → 本地模拟 SOCKS/TLS 上游。一个虚构 Claude 账号，3 个并行请求。
- Codex：同一个实际中央 CPA → 实际独立 Codex 桥接器 → 另一容器命名空间中的模拟 SOCKS/TLS 上游。一个虚构 Codex 账号，3 个 HTTP 和 2 个 WebSocket 并行请求；静默 WS 失败后剩 4 个。
- 中央实际启用网络限制；Claude 不使用 Codex 桥接器。只有本轮中央测试容器挂载 Docker 控制 socket，用于固定的测试容器调用，未控制生产容器。
- broker 的账号列表、就绪状态和测试账号初始化使用 fixture；本轮不是完整管理控制器的健康检查、启动恢复、授权或备份重测。容器的外网隔离由 Docker `network=none` 保证，测试初始化的网络证明文件不替代生产 nftables 验收。
- 64 KiB 虚构正文。活跃流每 10 秒返回 1 KiB 文本；静默流先返回开始事件，然后等 3605 秒；延迟响应场景在 3605 秒后才发 HTTP 响应头。WebSocket 静默场景在开始事件后没有上游数据或心跳回复。
- 使用本地模拟模型数据和固定 usage 值，验证传输、持续时间与资源；不用于证明真实模型 token 限制、生成能力、订阅计费或上游服务可持续响应一小时。
- 测试客户端直接接 CPA，未经过 NewAPI、Nginx 和公网链路。

## 实测结果

| 通道 | 场景 | 客户端耗时 | 结果 |
| --- | --- | ---: | --- |
| Claude HTTP | 持续流式 | 3605.133 秒 | 通过，200，414814 字节，message_stop |
| Claude HTTP | 开始后静默 | 3605.129 秒 | 通过，200，完整结束 |
| Claude HTTP | 延迟响应头 | 3605.146 秒 | 通过，200，完整 JSON 回复 |
| Codex HTTP | 持续流式 | 3605.045 秒 | 通过，200，798781 字节，response.completed |
| Codex HTTP | 开始后静默 | 3605.037 秒 | 通过，200，完整结束 |
| Codex HTTP | 延迟响应头 | 3605.042 秒 | 通过，200，完整 JSON 回复 |
| Codex WebSocket | 持续事件 | 3605.095 秒 | 通过，101，363 个事件，完整结束 |
| Codex WebSocket | 完全静默 | 300.078 秒 | 不通过，客户端 EOF；中央记录上游读取超时 |

三个 Claude 长请求的容器回执均由原 broker 完成账号、容器、请求、输入和输出摘要校验，数据库记录 completed / 200，无 stop_reason。另有一条短时准备请求。模拟上游每个场景仅有一次开始记录，没有自动重复模型任务。

### 静默 WebSocket 的原因

日志明确为 `read unix @->/lab/run/sockets/egress.sock: i/o timeout`，上一事件是非终止的 `response.created`。有效源码 `src/internal/runtime/executor/codex_websockets_connection.go` 保留原版 `codexResponsesWebsocketIdleTimeout = 5 * time.Minute`；每次读消息延长底层读取期限。

因此这项是**原版既有的空闲读取策略**，不是新增桥接给所有任务设置了五分钟总时限。本轮未修改它。桥接建连阶段的 20～30 秒期限在连接成功后清除；管理接口自己的短超时也不等于模型任务总时限。

超时后桥接活动连接从 5 降为 4，其他 7 个请求继续完成。全部任务结束后活动连接为 0。不能据此宣称所有协议、所有静默情况都已支持一小时。

## 资源实测

每约 10 秒记录一次，共 371 次双容器采样；峰值同时读取内核高水位。CPU 的 100% 代表占满一个逻辑核，不是整台机器。

### 整个测试容器（cgroup 口径）

| 对象 | 待命末内存 | 全程内核峰值 | 结束约两分钟后 | 运行阶段平均 CPU |
| --- | ---: | ---: | ---: | ---: |
| Claude 测试容器 | 55.6 MiB | 122.8 MiB | 60.3 MiB | 单核 0.66% |
| 共享中央测试容器，含 Codex 桥接 | 49.9 MiB | 94.0 MiB | 56.6 MiB | 单核 1.14% |

这些值包含本地模拟上游、测试驱动、实际 broker 和采样进程。中央服务为两条路径共用，不能把其全部开销算成 Codex 每账号成本。测试没有启动完整生产管理面板、浏览器和桌面服务，也没有大上下文/高吞吐负载。

### 实际 Go 进程（RSS 口径）

| 程序 | 待命末 RSS | 全程观测峰值 | 结束后 RSS | 运行阶段平均 CPU |
| --- | ---: | ---: | ---: | ---: |
| Claude Go worker | 37.9 MiB | 46.2 MiB | 40.7 MiB | 单核 0.011% |
| Claude Go 网络管理器 | 35.7 MiB | 37.7 MiB | 37.7 MiB | 单核 0.265% |
| 共享中央 Go CPA | 69.4 MiB | 85.4 MiB | 70.9 MiB | 单核 0.064% |
| Codex Go 桥接器 | 6.4 MiB | 6.7 MiB | 6.7 MiB | 单核 0.003% |

RSS 与 cgroup 计费内存口径不同，共享页面的归属也不同，不能直接相加。Claude 每个在途请求还创建一个固定调用进程：运行中的采样显示各约 18.5～18.7 MiB 私有脏页，三个进程结束后全部退出；对应中央侧的三个 Docker CLI 辅助进程也全部退出。Codex 没有这类逐请求调用辅助进程。

两个容器全程没有 OOM。结束后内存明显回落，但两分钟内未完全等于初始值；本轮没有进一步判定差额的完整来源，也不能凭一次运行宣称无长期泄漏。

容量结论限于这组无浏览器、低速小数据流的负载。可确认新增 Codex 桥接本身开销很小，但没有测十个账号、饱和并发或最大正文，不能据此直接缩小生产限制。保留现有限额，目标 Linux 原生性能和完整生产服务开销另验收。

## 输入保留与构建证据

- 本轮未改模型、OAuth、profile/roles、usage、最终发送层或 cc_version 的有效源文件；六项均与上述提交一致，记录在 `fixtures/long-task-hour/claude-input-review.json`。这是源码输入核对，不是六类真实接口重新抓包。
- Claude worker 重新编译后与原候选 worker SHA256 相同：`7bf00ddabad8bae3c0f64d97e020406375bbd8023149fe7ed1d433ebbc7fb148`。
- 中央 SHA256：`9e2f5f69f77358f127f5e75158ec3e767af29c8d2de31f9f1c0847911740bb18`。
- Codex 桥接 SHA256：`8e7dfcfecbec10637c2b9736ad0536bf00a4d3c8920721ca2bb4468c0223363e`。
- 修改仅涉及离线测试脚本、汇总及记录，未调整产品超时、请求头、正文或刷新逻辑。测试配置 request-retry 为 0。

## 证据与下一步

- [结果、耗时、回执摘要与资源汇总](fixtures/long-task-hour/summary.json)
- [逐次资源记录](fixtures/long-task-hour/resources.csv)
- [WebSocket 原生超时日志](fixtures/long-task-hour/websocket-timeout.txt)
- [结束后连接数](fixtures/long-task-hour/bridge-after-tasks.json)与[临时容器清理](fixtures/long-task-hour/cleanup.json)
- 运行脚本：`tests/run_long_task_lab.py`、`tests/long_task_lab.py`；汇总脚本：`tests/summarize_long_task_lab.py`。实际运行使用本地已编译 ARM64 worker 和临时证书，不从生产账号读取凭据。

1. 已完成本地 CPA 两通道的一小时传输及资源观测；持续有事件的 WS 与完全静默 WS 结论必须分开。
2. 完全静默 WS 如也要求一小时，需单列决定是否调整原生空闲策略；本轮保持原版，没有用重试或重放掩盖断开。
3. 正式接入仍需核对目标 Linux 资源与完整 NewAPI/反向代理超时、发布排空和回滚；真实 Codex 授权与模型行为另行最小验收，不能扩大本次离线结论。
4. Mac 公网 SOCKS 的严格内核限制仍是原有开发缺口；本轮 ARM64 容器长任务通过不解决它。
5. 浏览器登录/验证/回调、重置卡和请求头重复覆盖审计仍为独立保留项。OAuth、Go 模型请求头与 cc_version 继续按关联准则核对。
