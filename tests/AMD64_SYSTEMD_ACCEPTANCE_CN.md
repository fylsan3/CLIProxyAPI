# 独立 Linux AMD64 自启、重启与资源限制验收

2026-12-01，Asia/Tokyo。未连接生产服务器，未挂载或读取现有 Claude 账号，未修改 NewAPI。所有请求均使用虚构账号及回环模拟上游。

## 实际环境

- Mac ARM64 上的独立 QEMU TCG **完整 x86_64 虚拟机**，Ubuntu 24.04.5 LTS，Linux 6.8.0-147-generic，systemd 为真实 PID 1，真实 cgroup v2 和 nftables。不是 ARM64 容器冒充 AMD64，也不是仅运行 AMD64 用户态。
- VM 仅承担验收宿主机角色，不改变产品中 Claude 每账号独立 Ubuntu 容器的设计。Claude 后端在本轮为独立 Unix socket 模拟控制器，不能据此声称真实 Claude 容器或真实订阅接口已验收。
- VM 2 vCPU / 2 GiB 内存 / 8 GiB 虚拟磁盘，无宿主目录挂载。准备阶段下载 Ubuntu 镜像及系统工具；随后 guest nftables 阻止非回环主动外联，只允许 SSH 管理连接的回包。模型、授权和 SOCKS 均为本地模拟。
- 原候选 Linux AMD64 二进制原样使用，未重新构建 Go：中央 SHA256 `82bb133c1ee64e6f4db2d0bd4eea7e1110dade533dd48982c44e26c126c7dfa0`；桥接 SHA256 `dcefd685eed3b6421d64d9819236fb215ede6afeb0c8847140fbd36ab10c9300`。
- 全系统模拟可验证 ABI、启动、权限和内核限制，**不能代表原生 AMD64 性能或生产吞吐量**。

## 10 项实测结果

| 项目 | 结果 |
| --- | --- |
| 桥接被屏蔽时中央冷启动 | 通过，中央可启动并完成模拟 Claude 请求 |
| AMD64 候选实际运行 | 通过，虚构 Codex 经专属 SOCKS 回复；模拟 Claude 走单独控制通道 |
| 整机关机重启及持久化 | 通过，boot_id 改变，中央/桥接/防火墙自启，新请求成功；虚构凭据和代理文件摘要不变，无重新授权 |
| 实际 CPU 限额 | 通过，50% 单核等价配额触发 80 个节流周期，期间模拟 Claude 回复成功 |
| 桥接 SIGKILL 后恢复 | 通过，systemd 自动重启桥接，新 Codex 请求成功；中央 PID 保持不变 |
| 实际内存硬上限 | 通过，桥接 cgroup 的超限测试进程被内核终止，systemd 按 OOMPolicy 重启服务；中央不重启 |
| 修复后的安装器 | 通过，策略目录 0755，服务用户可读取；安装器自身不启动桥接或重启中央 |
| 出口规则加载失败 | 通过，桥接不能启动，原拒绝规则仍保留，模拟 Claude 正常 |
| 恢复出口规则 | 通过，新 Codex 请求恢复，无需重启中央 |
| 禁止桥接使用 swap | 通过，实际 cgroup `memory.swap.max=0`；本 guest 没有交换设备，因此未做真实换页负载试验 |

机器记录为 10 项：其中“整机重启”与“账号/代理持久化”是一项联合检查。没有重复运行此前已通过的 HTTP/WebSocket/管理页全部回归。

## 实测发现与本轮修复

1. **安装器目录权限缺陷**：全局 `umask 0077` 使 `mkdir(mode=0755)` 实际生成 0700。虽然 endpoints 文件是 0644，专属桥接用户仍无法穿过父目录。启动日志确认为 `open /etc/cpa-codex/endpoints.json: permission denied`。增加显式目录 `chmod(0755)`；该目录只含无凭据的出口允许列表和规则，不放代理密码。私有代理状态仍保持原权限。临时树安装回归及 VM 内实际安装均通过。
2. **资源预算补全**：原来 MemoryMax 只限制内存，未显式限制交换内存。新增 `MemorySwapMax=0`，避免有 swap 的目标机把桥接压力转移到磁盘。最终 systemd 重启后核对实际 cgroup 为 0；这一补充未再次重复整机启动测试。

原版 CPA 没有这套新增独立桥接 systemd 安装器，因此以上是本项目新增部署层修复，没有改动 CPA 原生账号选择、刷新、冷却或 Claude 请求头逻辑。

## 资源限制与测试细节

| 限制 | 实际生效值 | 验证方式 |
| --- | --- | --- |
| MemoryHigh | 96 MiB | 实际 cgroup 读取，压力时观察到回收/节流 |
| MemoryMax | 160 MiB | cgroup 读取及内核 OOM 记录 |
| MemorySwapMax | 0 | 最终实际 cgroup 读取；guest 无 swap 设备 |
| CPUQuota | 50% 单核等价 | 实际 `cpu.max=50000 100000`，运行压力触发节流 |
| TasksMax | 64 | 实际 `pids.max` 读取；未另外耗尽进程数 |
| LimitNOFILE | 512 | 实际 `/proc/PID/limits` 读取；未另外耗尽文件描述符 |

压力辅助进程被加入**实际桥接服务控制组**，不是另一套仿制限制。初次内存测试被 MemoryHigh 持续节流，90 秒脚本等待超时；随后将软阈值临时放开，仅验证硬上限，原软阈值恢复。OOMPolicy=stop 会销毁旧 cgroup，因此测试脚本也修正为从内核终止记录和 systemd 重启结果取证，避免把控制组销毁误判为未执行。最终记录明确标注临时调整，不能把它描述为完整生产负载测试。

另一次测试在 `/healthz` 已正常、原生模型目录尚未载入时发请求，得到 model_not_found；用例改为同时等待模型列表完成加载。保留原生健康检查语义，没有为此改应用代码。

普通模拟请求后的服务内存只反映这组极小输入，不作为生产容量承诺。中央仍是共享进程，桥接的 cgroup 限制不会单独限制中央内部的 Codex 翻译/响应处理开销；该共同资源边界依旧存在。

## 证据与复现

- [最终结果](fixtures/amd64-systemd/result.json)
- [资源状态](fixtures/amd64-systemd/resources.txt)
- [内核 OOM 记录](fixtures/amd64-systemd/kernel-oom.txt)
- [安装器修复前权限](fixtures/amd64-systemd/installer-permission-before.txt)
- [Lima 配置](fixtures/amd64-systemd/lima.yaml)：固定 Ubuntu 镜像摘要。显式关闭全部业务端口转发；本次初期的 Lima 配置仅匹配通配监听，曾自动转发三个本地模拟端口到宿主 127.0.0.1，未暴露公网，测试后随 VM 停止。归档模板补全了所有接口匹配。

仅在独立 Lima 工作目录中创建 `cpa-amd64-acceptance`；不可把下列 runner 指向生产：

```sh
LIMA_HOME=/private/tmp/cpa-amd64-lima limactl start --name cpa-amd64-acceptance --tty=false tests/fixtures/amd64-systemd/lima.yaml
python3 tests/run_amd64_systemd.py provision
python3 tests/run_amd64_systemd.py setup
python3 tests/run_amd64_systemd.py reboot
python3 tests/run_amd64_systemd.py after-reboot
python3 tests/run_amd64_systemd.py limits
python3 tests/run_amd64_systemd.py recovery
python3 tests/run_amd64_systemd.py installer-check
python3 tests/run_amd64_systemd.py firewall-failure
python3 tests/run_amd64_systemd.py collect
python3 tests/run_amd64_systemd.py stop
```

## 距离上线仍差什么

1. **剩余专项验收**：完整一小时任务、较大并发与非推荐入口的资源边界、嵌入管理页完整登录流程；此前的分钟级模拟不能替代这些项目。
2. **目标主机发布预检及版本回滚实操**：核对真实服务名、用户、内核能力、原有权限/防火墙和共享中央维护窗口。本轮已验收配置故障回滚，尚未完成真实部署结构下的跨版本回滚。无需重新迁移现有 Claude 环境。
3. **独立 Codex 真实账号最小验收及测试 NewAPI 联调**：需要后续明确范围；本轮完全未调用真实账号，不借此测试现有 Claude。
4. **最后正式切换与观察**：保留原中央回滚产物、账号数据和凭据，确认新增 Codex 通道后观察真实错误率与资源。当前没有发布。

Mac 公网 SOCKS 严格内核隔离仍有实现缺口；它属于 Mac 方案，不阻止继续完成 Linux 方案。浏览器授权流程、重置卡及请求头重复覆盖审计仍按原待办保留；OAuth、模型头、cc_version 三项联动核对结果见 [请求头专项报告](CLAUDE_8110_HEADER_AUDIT_CN.md)。
