# Codex 静默 WebSocket 一小时补验收

2026-12-02（Asia/Tokyo）。本轮只修改独立 `codex` 候选，没有发布中央 CPA、操作现有 Claude 账号或调用真实模型。NewAPI 周期参考估算的生产更新为独立任务，不代表本候选已发布。

## 修改与影响

- 有效覆盖文件 `src/internal/runtime/executor/codex_websockets_connection.go`：底层 WebSocket 读取空闲期限从原生 5 分钟改为 65 分钟，容纳一小时静默回复及余量。
- 不设置任务总时限；连接建立握手仍为 30 秒，取消、断开、重试和账号选择沿用原生处理。
- 该常量也参与已完成会话的空闲读取期限。没有主动关闭且没有新数据的连接、未能及时识别的失联连接可能保留更久；不是只延长正在生成的请求。现有取消和终止事件处理仍能提前释放。
- 不修改 Claude 通道、独立容器、请求头策略、正文版本、OAuth 或刷新逻辑。共享出站桥接仍不供 Claude 使用。

## 已完成

1. 先在旧常量下复现新测试失败：实际底层读期限为 5 分钟，测试要求 65 分钟；随后修改常量。
2. 修改后 14 个顶层测试通过，含期限、活动心跳、空闲过期、失联读取、会话复用、双向 WebSocket、背压及取消处理。部分原生用例主动缩短测试连接期限，不把这些秒级检查描述为已跑满一小时。
3. 独立中央 → Codex 桥接 → 模拟 SOCKS/TLS 上游 → 客户端的短时静默 WebSocket 已通过，临时容器已清理。只创建一个 Codex 测试容器，不挂载 Docker 控制 socket，不启动 Claude 容器。
4. 统一入口完成 Linux ARM64 与 AMD64 中央程序构建。ARM64 实际运行；AMD64 本轮仅交叉编译，没有重复此前的独立系统启动验收。
5. 六组 Claude 必检输入、overlay 映射和策略快照与基准 `8bf98128c9c408e274daaa157d6edec7c4f098a3` 一致；冻结输入校验通过。这是源码输入核对，不是重新抓取真实账号请求。

## 启动时记录（现已完成，见末尾结果）

3605 秒完全静默 WebSocket 单项补测，结束后观察 120 秒资源回落。证据目录 `evidence/cpa-long-1796138530/`；只有 `manifest.json` 写入完成结果且 `central/results.json` 为 passed 后才能算通过。测试运行器遇到失败或未完成会非零退出。

本轮不重复此前已通过的七个一小时场景，不干扰另行运行的 Claude Code 24 小时内存/RPM 试验。

## 构建与证据

| 对象 | SHA256 |
| --- | --- |
| Linux ARM64 中央程序 | `1d064b0d7a8f610434df4f705d316341fcdf4f81f30af46b71cb0ff2f2bd6a3c` |
| Linux AMD64 中央程序 | `2d8747b9df5ac5b7a259971e083f2f36a62135ca38fe0c8d7f9f1fb1412ac321` |
| 未修改的 ARM64 桥接器 | `8e7dfcfecbec10637c2b9736ad0536bf00a4d3c8920721ca2bb4468c0223363e` |

- `evidence/codex-long-idle/before.log`：原问题复现。
- `evidence/codex-long-idle/after.log`：14 项检查。
- `evidence/codex-long-idle/claude-input-review.json`：六项输入核对。
- `evidence/cpa-long-1796138485/`：短时链路检查。
- `tests/codex_long_idle_check.py`：离线原生测试运行器。
- `tests/run_long_task_lab.py --codex-silent-only --central <本轮产物>`：单项长任务运行入口，默认测试全部场景的行为保留。

## 下一步

先完成正在运行的一小时补测并归档结果，再完成候选发布清单、测试 NewAPI 接入和目标 Linux 主机预检；真实 Codex 授权和模型行为仍单列最小验收。Mac 公网 SOCKS 的严格内核限制缺口仍保留，不以本次 Linux 构建替代。

OAuth、Go 请求头与 cc_version 三项关联，继续同步核对。浏览器登录/验证/回调、重置卡和重复覆盖审计仍是原有独立待办。

后续已加入实际 NewAPI 的并行长链路验收；统一进度和最终收集结果见 [联调报告](CODEX_NEWAPI_LONG_ACCEPTANCE_CN.md)。本文件上面的“正在执行”记录是启动时状态，以统一报告中的实际完成结果为准。

## 2026-12-02 完成状态

本项实际持续 3605.064 秒并通过；NewAPI 的三项并行一小时等待亦通过，统一结果见 [联调报告](CODEX_NEWAPI_LONG_ACCEPTANCE_CN.md)。随后同一 AMD64 产物在目标服务器的无外网隔离容器完成六项短时验收，见 [目标机报告](../codex_deploy/TARGET_ISOLATED_ACCEPTANCE_CN.md)。未切换生产，未使用真实账号。
