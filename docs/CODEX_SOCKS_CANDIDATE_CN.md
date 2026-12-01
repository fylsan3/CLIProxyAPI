# Codex 复用中央 CPA：候选运行说明

日期：2026-12-01（Asia/Tokyo）；版本：8.1.10-codex-candidate2；分支：codex。
这是独立候选，尚未安装到生产。Claude 和 NewAPI 的生产配置、账号盘及凭据均未操作。

## 请求路径

```mermaid
flowchart TD
    C[客户端 / NewAPI] --> CPA[一个中央 CPA]
    CPA -->|Claude 原路径| U[账号自己的 Ubuntu 容器]
    U --> CS[该账号 SOCKS]
    CS --> A[Anthropic]
    CPA -->|Codex 原生执行器：Unix Socket| B[共享 Go SOCKS 桥接进程]
    B --> S[凭据绑定的 SOCKS]
    S --> O[OpenAI]
```

Codex 不创建账号容器。原生 CPA 负责账号选择、协议处理、重试、冷却、授权和刷新；桥接器只传输字节，不修改请求头、正文或 TLS。Codex 凭据仍存中央原生 auth-dir，SOCKS 密码单独存桥接器的私有目录。Claude 的令牌仍在各自容器，未迁入中央。

中央的 Linux 禁止主动 TCP、UDP 出站规则保持不变。桥接器从 Unix Socket 接收目标，只允许 auth.openai.com、chatgpt.com、api.openai.com 的 443；实际 TCP 仅拨号到配置的 SOCKS IP/端口，目标域名交给 SOCKS。没有代理、代理停用、连接失败均不回退直连或全局代理。

本候选的桥接目标限制是 Go 应用层检查，尚未加独立的内核 IP 白名单。中央的内核出站限制已经在实际二进制测试中启用。不能把这两层描述成同一种强度。

## 候选启动条件

统一构建会产出 central/codex-bridge-linux-arm64、central/codex-bridge-linux-amd64 或 Mac 的 central/codex-bridge。使用绝对路径启动桥接器，参数为 `-state-dir` 和 `-socket-dir`；中央环境变量 `CPA_CODEX_EGRESS_DIR` 必须指向同一 socket-dir。该变量缺省时新增 Codex 模式关闭，Claude 仍按原路径运行。

两进程使用专属运行用户、私有目录；目录默认 0700，socket 和代理配置文件默认 0600。部署时不要把代理配置或原生 auth-dir 挂进 Claude 容器。Linux systemd / Mac launchd 的开机依赖、运行用户、权限和重启顺序尚未接入正式安装器，本文件不是可直接执行的生产发布清单。

## 页面与调用入口

构建后的管理页 → 账号管理 → **Codex 与 SOCKS 管理**。

1. 保存代理名称、SOCKS 地址及连接上限。代理地址目前要求 IP，暂不接受代理服务器域名，避免本地解析。
2. 可以只读获取已有 Claude 账号的 SOCKS，另存一条 Codex 代理记录；修改这条记录不会同步改写 Claude。共享出口本身的故障仍可能同时影响两者。
3. 选择代理，发起 Codex 原生授权。浏览器登录后复制回调地址，提交回调，再刷新列表。
4. 账号可启用、停用；更换绑定前必须先停用。停用沿用 CPA 原生语义，不额外承诺取消所有在途任务。
5. 程序使用 `/codex/v1`：models、responses、responses/compact、chat/completions。普通 HTTP 的 Codex 模型也支持现有 `/v1` 入口；同名跨提供方别名仍走既有容器路由，避免改变 Claude 分流。

浏览器本身没有经过这个桥接器，登录网络需单独配置；换令牌、刷新和模型请求经过桥接器。不要把“后台强制 SOCKS”理解成“浏览器自动绑定 SOCKS”。未创建新的浏览器容器，也未修改既有 Claude 浏览器流程。

## 限制与恢复

- 专用入口以及已分流的普通文本入口最多 8 个 Codex 在途请求；超出返回 429。Claude 不占这个配额。
- 桥接器最多 64 条连接，单代理默认 8 条，可设置 1–64。修改、停用或删除代理会关闭该代理当前的 Codex 连接，页面有确认提示。
- 代理恢复后保留原版 CPA 的冷却。刷新令牌不等于清理冷却；不会为立即恢复而自动跳过原版冷却。
- 桥接器只为建连设置 25 秒上限；建立后的字节转发不增加任务总时限。原生 OAuth、WebSocket 等原有期限仍存在，尚未完成一小时长任务实测。
- 共享中央进程仍共享 CPU、堆内存和进程故障域。并发限制不能替代内存隔离；不能保证恶意或极大请求完全不影响 Claude。
- 高级 Live、Realtime、图片/视频、CLI 特殊旁路、插件路由、外部自定义上游和代理域名尚未纳入本轮验收；8 请求入口限制也不能宣称覆盖全部历史别名。新增专用入口是本候选推荐范围。
- WebSocket 已验证实际拨号工厂的 Unix 转发、HTTP Upgrade、原样消息及失败关闭；尚未完成原生会话多轮恢复、整条模型流和长时间 WebSocket 验收。原 `/v1/responses` WebSocket 保持容器路线，新 Codex WebSocket 使用 `/codex/v1/responses`。

## 下一步

1. 完成独立桥接器的安装/自启、最小权限和内核出站约束；只在隔离目标测试环境验证。
2. 补 WebSocket 全链路、取消/长任务、混合大回复的资源预算和管理页交互验收；明确禁用或支持哪些高级入口。
3. 形成可回滚发布包及目标 Linux 验收后，再由用户授权真实 Codex 账号最小验证；不提前动生产 Claude。

既有浏览器登录/验证/回调、一小时任务、重置卡仍保留待办，没有因本候选通过而标记完成。
