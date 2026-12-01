# 1343 Responses WebSocket 安全与上线影响

2026-12-02，检查对象：NewAPI `faa6a5efc` 与 CPA `8.1.10-codex-candidate3` 加 65 分钟读取补丁。以下是工程审查，不是用户用途定性。本轮没有修改生产或加装公网策略。

## 已存在的保护

- 候选 Nginx 只给精确 `/v1/responses` 转发 Upgrade，目标固定为回环 NewAPI；不开放任意目标代理、不增加公网端口、不改变 8979 的管理白名单。
- NewAPI `router/relay-router.go` 在 Responses WS 握手前执行 `TokenAuth`；`controller/responses_websocket.go` 对每次 `response.create` 重新执行鉴权和模型速率限制。不是公开免密 WebSocket。
- 当前 NewAPI 一条 WS 只允许一项活动 response.create；CPA 独立 Codex 入口另有 8 项并发准入。此准入不覆盖全部 NewAPI 待首帧的连接，也不是共享进程 CPU/内存的硬隔离。
- 浏览器授权与 Claude 账号容器仍是原通道，共享 Codex 桥接器不接管 Claude。

## 仍需明确的风险

| 项目 | 当前事实 | 建议及影响 |
| --- | --- | --- |
| 传输机密性 | 1343 当前为 HTTP，升级后是明文 WS | 密钥和正文仍可能被网络路径上的第三方读取；随机路径不提供加密。公网最终建议 HTTPS/WSS，端口仍可保留 1343；未具备证书条件时可用受控隧道或 VPN |
| 隐藏地址 | 标准路径 `/v1/responses` | 随机前缀只能减少随意扫描，不能代替鉴权；客户端须支持自定义 base URL，不应频繁轮换或把 API key 放进 URL |
| 空闲连接占用 | 首个 response.create 前没有单独读期限；默认单消息上限 128 MiB；Nginx 候选读等待 3900 秒 | 应增加首帧等待上限、每令牌/全局连接配额，入口握手限速。限握手不限制升级后的消息；仍保留应用层模型限流。首帧超时不应截断已开始的一小时任务 |
| 浏览器跨站连接 | `controller/relay.go` 共用 upgrader 的 `CheckOrigin` 返回 true | 有鉴权，不能据此称为匿名绕过；浏览器接入可采用 Origin 白名单，CLI 无 Origin 情况需兼容。更改共用 upgrader 前要考虑其他 WS 路由 |
| 资源竞争 | CPA/NewAPI 与 Claude 共用宿主机，中央共用进程 | 限额、连接数、独立桥接进程约束有帮助，但候选异常或资源耗尽仍可能拖慢 Claude |
| 长等待 | NewAPI 两项进程级期限调整到 3900 秒；Codex 读取期限 65 分钟也会延长未关闭的空闲会话保留 | 增大等待窗口不能替代连接清理；NewAPI 调整作用于所有渠道，实施需排空并重启，不应宣称零影响 |

前两层建议优先于随机地址。若未来启用 IP 白名单，需确认客户来源范围；不能将管理页两条 IP 白名单直接套到多客户端模型入口。

## 没有真实 Codex 最小验收时

已证明：模拟 SOCKS/TLS、真实候选程序和 NewAPI 的 HTTP/流式/WS/取消/错误链路及一小时等待能运行，目标 AMD64 可启动。尚未证明：真实授权、令牌刷新、实际订阅模型权限、真实上游字段/额度/错误及绑定代理实际连通行为。

可以冻结、推送、离线安装检查；不能把真实 Codex 标为验收通过。直接生产切换会同时承担真实接口未知和共享程序变更风险。保守方案：现有 Claude 保持原发布，Codex 候选留在独立入口；待账号可用时只做最小验收，之后排空切换。现阶段不要求用户重新登录 Claude。

## 依据

- Nginx WebSocket 代理说明：https://nginx.org/en/docs/http/websocket.html
- Nginx 连接数限制：https://nginx.org/en/docs/http/ngx_http_limit_conn_module.html
- OWASP WebSocket 安全建议：https://cheatsheetseries.owasp.org/cheatsheets/WebSocket_Security_Cheat_Sheet.html
- 本地源码：NewAPI `router/relay-router.go`、`controller/responses_websocket.go`、`controller/relay.go`、`relay/responses_websocket.go`；CPA `src/internal/api/codex_bridge_admission.go`、`src/sdk/codexbridge/admission.go`。
