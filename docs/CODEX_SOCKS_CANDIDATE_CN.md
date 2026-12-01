# Codex 复用中央 CPA：候选运行说明

日期：2026-12-01（Asia/Tokyo）；版本：8.1.10-codex-candidate3；分支：codex。
这是独立候选，尚未安装到生产。Claude 和 NewAPI 的生产配置、账号盘及凭据均未操作。

## 用户确认的架构准则

2026-12-01 用户明确要求：共享出站桥接器只服务非 Claude 通道；Claude 始终独立运行。

- Claude：中央 CPA → 账号自己的 Ubuntu 容器/Go 执行器 → 该账号 SOCKS → Anthropic。授权、刷新、用量和模型等账号后台操作留在该账号环境，浏览器继续沿用原容器内流程。
- Codex：中央 CPA 原生执行器 → 共享出站桥接器 → 绑定的 SOCKS → OpenAI。当前仅 Codex 已接通；其他非 Claude 服务不是自动支持。
- Claude 不经过该共享桥接器，也不以它作为故障回退。桥接器启停和策略维护不能顺带操作 Claude 容器、凭据或配置。
- 独立的是账号执行环境与出站路径，中央 CPA 仍可共用。原有中央到 Claude 容器的控制通道保留，不属于这里的共享出站桥接器。
- 复用同一个 SOCKS 地址仅表示出口地址复用，不合并两条通道的配置、凭据或环境。

本轮只读核对：模型分流仅把 Codex 模型送入原生分支；强制桥接代理选择限定 `auth.Provider == "codex"`；桥接默认目标列表仅包含 OpenAI 域名，没有 Anthropic。结论针对当前候选源码的正常配置路径，不替代生产运行验收。后续接入新服务、升级和发布都需继续核对上述边界。新增进程级故障与流式验收已通过，中央不再等待桥接服务启动，见 [隔离验收](../tests/CODEX_CLAUDE_ISOLATION_CN.md) 和 [目标验收清单](../codex_deploy/RELEASE_CHECKLIST_CN.md)。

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

新增 Linux 独立用户的内核 IP/端口白名单，已在闭网容器真实加载验证；中央原有内核出站限制保持不变。生产宿主机尚未安装。Mac 公网 IP 白名单尚未实现，生成器明确拒绝此配置，不放宽为任意主机。

## 候选启动条件

统一构建会产出 central/codex-bridge-linux-arm64、central/codex-bridge-linux-amd64 或 Mac 的 central/codex-bridge。使用绝对路径启动桥接器，参数为 `-state-dir` 和 `-socket-dir`；中央环境变量 `CPA_CODEX_EGRESS_DIR` 必须指向同一 socket-dir。该变量缺省时新增 Codex 模式关闭，Claude 仍按原路径运行。

独立安装器已加入 Linux systemd 和 Mac LaunchAgent 配置。Linux 用不同运行用户和通信组；私有目录 0700、代理文件 0600、共享 socket 0660。中央不读取桥接代理密码目录。安装流程不重启现有服务；独立完整 AMD64 Ubuntu VM 的开机、重启和实际资源限制已验收；生产主机未安装。详见 [安装设计](../codex_deploy/README_CN.md)。

## 页面与调用入口

构建后的管理页 → 账号管理 → **Codex 与 SOCKS 管理**。

1. 保存代理名称、SOCKS 地址及连接上限。代理地址目前要求 IP，暂不接受代理服务器域名，避免本地解析。
2. 可以只读获取已有 Claude 账号的 SOCKS，另存一条 Codex 代理记录；修改这条记录不会同步改写 Claude。共享出口本身的故障仍可能同时影响两者。
3. 选择代理，发起 Codex 原生授权。浏览器登录后复制回调地址，提交回调，再刷新列表。
4. 账号可启用、停用；更换绑定前必须先停用。停用沿用 CPA 原生语义，不额外承诺取消所有在途任务。
5. 程序使用 `/codex/v1`：models、responses、responses/compact、chat/completions。普通 HTTP 的 Codex 模型也支持现有 `/v1` 入口；同名跨提供方别名仍走既有容器路由，避免改变 Claude 分流。

浏览器本身没有经过这个桥接器，登录网络需单独配置；换令牌、刷新和模型请求经过桥接器。不要把“后台强制 SOCKS”理解成“浏览器自动绑定 SOCKS”。未创建新的浏览器容器，也未修改既有 Claude 浏览器流程。

## 限制与恢复

- 专用入口、原生 /backend-api/codex 模型别名及已分流普通文本入口共享 8 个 Codex 任务/会话名额；超出返回 429。模型列表不占名额。专用入口和直接别名在解析正文前限流，正文及解压后内容默认最多 32 MiB，保留更小的已有配置值。普通混合 /v1 入口仍先按原逻辑解析模型，不能声称同样具备解析前的 Codex 预算。Claude 不占 Codex 名额。
- 桥接器最多 64 条连接，单代理默认 8 条，可设置 1–64。修改、停用或删除代理会关闭该代理当前的 Codex 连接，页面有确认提示。
- 代理恢复后保留原版 CPA 的冷却。刷新令牌不等于清理冷却；不会为立即恢复而自动跳过原版冷却。
- 桥接器只为建连设置 25 秒上限；建立后的字节转发不增加任务总时限。原生 OAuth、WebSocket 等原有期限仍存在，尚未完成一小时长任务实测。
- 共享中央进程仍共享 CPU、堆内存和进程故障域。并发限制不能替代内存隔离；不能保证恶意或极大请求完全不影响 Claude。
- 开启严格 Codex 模式时，Codex Live、Realtime 和 alpha/search 返回 501，避免把未经验证的旁路当作已支持。通用 /v1/tunnel 不属于 Codex 专有端点，保留原行为。图片/视频、插件路由、外部自定义上游仍未纳入支持范围；不能宣称全部历史入口已获独立内存隔离。
- WebSocket 已验证实际拨号工厂的 Unix 转发、HTTP Upgrade、原样消息及失败关闭；尚未完成原生会话多轮恢复、整条模型流和长时间 WebSocket 验收。原 `/v1/responses` WebSocket 保持容器路线，新 Codex WebSocket 使用 `/codex/v1/responses`。

## 下一步

1. 独立 Linux AMD64 自启、重启、资源限制及配置回滚已通过，见 [报告](../tests/AMD64_SYSTEMD_ACCEPTANCE_CN.md)。接下来核对真实目标部署结构并做跨版本回滚演练；不重复迁移 Claude 账号。
2. 完成一小时长任务/静默任务的期限审查与实测，以及非专用入口和极端大回复的资源边界；Mac 公网 SOCKS 内核隔离另有开发缺口。
3. 上述通过后再准备正式发布包；真实 Codex 最小验证另按授权执行，NewAPI 仅在测试环境接入。

管理页的 8 项实际浏览器交互已通过虚构接口验证；嵌入正式管理登录后的完整发布页验收仍属于目标候选验收。结果见 [candidate3 报告](../tests/CODEX_CANDIDATE3_ACCEPTANCE_CN.md)。

既有浏览器登录/验证/回调、一小时任务、重置卡和请求头重复覆盖审计仍保留待办，没有因本候选通过而标记完成。OAuth、Go 请求头、cc_version 三项本轮保留原值，打包联动提醒仍触发。

Claude 请求头专项复核：模型 12 项覆盖、OAuth/刷新/资料/角色/用量策略及正文基础版本均与升级前一致。具体差异与原生兜底例外见 [专项报告](../tests/CLAUDE_8110_HEADER_AUDIT_CN.md)。
