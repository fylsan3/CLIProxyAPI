# 8.1.10 升级：Claude 请求头专项核对

2026-12-01，Asia/Tokyo。本轮只读源码和既有闭网样本；没有调用账号，没有采集新的生产请求，没有修改请求头或正文。

## 比较范围与结论

升级前：`4be7572f44abd6bb623c37f3e5b6ff21a352abe6`；当前核对：`9bcd7a96483d3c0b868d8fb43bbea437f8ab7bc8` 的候选代码。

按各自 `overlay-inputs.json` 还原实际构建输入进行比较，不能仅比较 `src/` 是否新增文件。22 个相关实现文件中，17 个完全相同；其余 5 个差异已逐份归档。

**模型 12 项最终覆盖、OAuth 换令牌/刷新、资料、角色、用量策略及容器最终发送层没有被这次升级改动。** 原生模型请求文件虽有变更，完整请求头处理函数仍与升级前逐字相同。统一策略摘要仍为 `983194c8dcee0166fc9321e8b620816524d559dd491148c51b2f2990e67813dd`。

## 模型请求覆盖

下表是保留的源码规则，升级前后相同。既有离线样本验证过这些字段；不是本轮生产抓包结果。

| 请求头 | 升级前 | 当前候选 |
| --- | --- | --- |
| User-Agent | `claude-cli/2.1.331 (external, sdk-cli)` | 相同 |
| X-Stainless-OS | 账号容器固化值 | 相同，非中央宿主机值 |
| X-Stainless-Arch | 账号容器固化值 | 相同，非中央宿主机值 |
| X-Stainless-Runtime | `node` | 相同 |
| X-Stainless-Runtime-Version | `v26.12.1` | 相同 |
| X-Stainless-Lang | `js` | 相同 |
| X-Stainless-Package-Version | `0.128.0` | 相同 |
| X-App | `cli` | 相同 |
| Anthropic-Dangerous-Direct-Browser-Access | `true` | 相同 |
| Anthropic-Version | `2023-06-01` | 相同 |
| Accept | `application/json` | 相同 |
| Accept-Encoding | `gzip, deflate, br, zstd` | 相同 |

这些是当前程序的声明值，不是对 Go 内部运行时或官方当前最新版的证明。没有在本轮重新查询或升级官方 Claude Code。

## OAuth、刷新和用量

| 请求 | 升级前与当前容器最终规则（相同） |
| --- | --- |
| 授权码换令牌 | UA `axios/1.15.2`；JSON；`Connection: keep-alive`；删除 Cache-Control |
| 刷新令牌 | 与换令牌共用 token 策略，上述值相同 |
| 查询 profile | UA `claude-code/2.1.331`；JSON；`Cache-Control: no-cache`；keep-alive |
| 查询 roles | UA `claude-code/2.1.331`；删除 Content-Type、Cache-Control；keep-alive |
| 查询 usage | UA `claude-cli/2.1.331 (external, sdk-cli)`；JSON；`Anthropic-Beta: oauth-2025-04-20`；删除 Cache-Control；keep-alive |

这些账号请求还共用 `Accept: application/json, text/plain, */*` 和 `Accept-Encoding: gzip, compress, deflate, br`。实际 Authorization 按当前账号令牌提供；不复制进报告。roles 的 Content-Type 是明确删除，而不是未核实。

用量请求既有样本路径为 `/api/oauth/usage?cedar_ember=1&skip_spend=1`。读取用量入口、原生认证方法、刷新控制器和最终 `providerTransport` 均未改变。重置卡消费与浏览器请求不属于本轮新增实测。

注意：**非容器的原生 usage 路径**此前就使用 `native_usage`（继承 profile）；**容器最终 usage 路径**使用上表的 usage 策略。这是原有路径差异，不是 8.1.10 新增的变化。

## 正文版本与确实存在的其他差异

| 项目 | 结论 |
| --- | --- |
| `cc_version` 基础版本 | 仍由统一策略 `client_version=2.1.331` 提供，不跟随 CPA 8.1.10 改为其他版本 |
| `cc_version` 三位后缀 | 计算实现未变；由输入文本和版本计算，不是所有请求固定同一个后缀 |
| `cc_entrypoint` | 本轮未修改原有生成逻辑 |
| 原生模型兜底 UA | 无容器最终覆盖时使用 `CLIProxyAPI/` 加构建版本；升级构建版本会影响这一路径。容器 model 策略会覆盖该 UA |
| advisor 工具 | 请求文件重构了工具检测辅助函数；cloaking 在声明 advisor 工具时改变 system 布局条件。不是请求头覆盖变更，不能说所有正文处理完全未变 |
| `/v1/messages` 路由 | 新增原生 Codex 模型识别和 Codex 容量控制；Claude 仍走独立账号容器 |
| 代理选择 | 新增分支明确限于 `auth.Provider == "codex"`，没有把 Claude 改走共享出站桥接器 |
| 输入 token 辅助状态 | 原版升级释放不需要的原始请求引用，属于内存保留优化，不修改出站请求头 |
| 错误处理 | Claude 格式处理器新增 Google/Gemini token 超限文本归一化，不是 Claude 账号请求头变更 |

既有 `worker-wire.json` 中原生兜底 UA 为 `CLIProxyAPI/8.1.1`，因为那条测试**主动固定**了 `buildinfo.Version="8.1.1"`；不能用它证明当前构建仍是 8.1.1。

## 证据与复核方法

- [机器可读比对](fixtures/claude-8110-header-audit/result.json)：文件前后摘要、策略解析、历史样本摘要。
- 同目录 5 份 `.diff`：所有非相同相关文件的有效输入差异。
- [已有闭网最终发送样本](fixtures/upgrade-8110/worker-wire.json)：7 条 OAuth/账号请求、2 条最终模型请求、1 条固定版本的原生兜底请求。
- `python3 tests/audit_claude_8110_headers.py`：重新执行只读核对；不会发请求。

后续若正式发布，只检查实际部署产物摘要与本候选对应关系；不能用本轮源码核对替代生产发送观测。OAuth、模型头和正文版本三项仍需联动核对，本轮三项均未修改。
