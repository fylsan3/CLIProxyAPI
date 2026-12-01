# Codex 独立安装与启动设计

2026-12-01（Asia/Tokyo），candidate3。安装器已实现，尚未在生产运行。本目录不迁移 Claude 账号，不保存 Claude 凭据，不改变 NewAPI。

## Linux

`render.py` 生成安装清单；`install.py` 校验二进制摘要、系统和架构后安装。需要目标机已有 `cpa-central` 用户、systemd、nftables；生产服务名和启动参数必须在目标验收时核实。

1. 生成 `endpoints.json`：只包含允许的 SOCKS IP 和端口，无密码。新安装可以为空，表示不允许任何出口。
2. 新建 `cpa-codex-bridge` 用户和 `cpa-codex` 通信组。代理密码仍在 `/var/lib/cpa-codex-bridge/proxies.json`；目录 0700，文件 0600。
3. `cpa-codex-firewall.service` 先加载独立 nftables 表，只约束桥接用户：允许名单内 TCP IP/端口，其余 IPv4/IPv6 流量拒绝，不为已有连接留旁路。
4. 防火墙成功后才启动 `cpa-codex-bridge.service`。桥接程序还加载同一允许列表；页面设置未放行的代理返回明确错误。
5. Unix socket 目录 0750、socket 0660，由通信组连接。中央不获得代理密码目录权限。
6. 中央仅增加环境变量、通信组和可选只读 socket 路径。使用 `Wants`，不使用 `After`、`Requires`、`BindsTo` 或 `PartOf` 绑定桥接服务；中央不等待桥接启动，桥接故障不应连带停止 Claude 路径。

安装器**不启动或重启任何服务**。它安装开机配置并启用新桥接服务，中央在后续计划发布/重启时读取附加配置。已在独立完整 x86_64 Ubuntu VM 实测安装与整机重启，未安装到生产。

桥接服务资源设置：MemoryHigh 96 MiB、MemoryMax 160 MiB、MemorySwapMax 0、CPUQuota 50%、TasksMax 64、文件描述符 512。它们只限制桥接器，不能替代中央进程的内存隔离。服务停止宽限 3700 秒不是模型执行总时限。

### 更换 SOCKS 地址

已放行端点可以直接在管理页新增或编辑代理凭据；新增 IP/端口需要运维更新主机允许列表和防火墙，再重启**桥接器**。本轮没有开发页面提权修改防火墙，不会因页面保存而自动扩大内核权限。修改策略会中断 Codex 连接，应安排 Codex 排空；不操作 Claude 容器。

退出候选时先停用 Codex 接入，再去掉中央附加配置、按窗口重启中央，停止桥接服务。仅在确认桥接进程已停止后删除专用防火墙表。不要重置全机防火墙，不删除账号目录。具体步骤见 [目标验收与回滚清单](RELEASE_CHECKLIST_CN.md)；该清单尚未在目标机执行。

## Mac

提供 LaunchAgent 生成/安装、开机登录启动、异常重启，以及中央 `--codex-sockets` 接入参数；默认不开启，不改变原启动方式。

已实际确认 macOS sandbox 地址语法只接受 localhost 或通配主机，不能用该语法按任意公网 IP 放行。本版**拒绝生成公网 SOCKS 的 Mac 内核策略**，不使用任意主机通配符替代。当前仅支持本机 SOCKS 监听端口的受限实验；应用层仍检查配置的确切 IP/端口。localhost 内核规则可能同时涵盖 IPv4 和 IPv6 回环，不能描述成指定单一 IP 的完整内核隔离。

Mac 公网 SOCKS 的完整内核隔离仍需开发独立方案，因此当前 Mac 安装包不能宣称已达到 Linux 的严格公网出口能力。LaunchAgent 的登录自启与现有中央服务整机重启组合尚未实测。

## 已验证与未验证

- Linux ARM64 闭网容器：nftables 真实加载；允许端点成功、错误 IP/端口及 UDP 拒绝、其他 UID 不受影响、空策略全部拒绝。
- Linux systemd：独立 Ubuntu AMD64 VM 实际自启、整机重启、崩溃恢复、策略失败及恢复通过；安装器权限缺陷已修复。
- Mac：临时受限子进程实际连接本机允许端口成功，错误端口和 UDP 拒绝；未修改系统全局防火墙。
- Linux AMD64：独立完整 x86_64 VM 已运行候选二进制，实际 CPU/内存限制通过；原生机器性能与生产部署结构仍需目标验收。见 [实测报告](../tests/AMD64_SYSTEMD_ACCEPTANCE_CN.md)。

测试文件见 `tests/codex_deploy_test.py`、`tests/codex_linux_policy.py`、`tests/codex_mac_policy.py`；正式迁移现有 Claude 账号不在本目录的任务范围。
