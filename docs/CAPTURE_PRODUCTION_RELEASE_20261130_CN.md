# 采样管理生产发布记录

日期：2026-11-30（Asia/Tokyo）。范围为采样数量开关、可视化和完整原始 JSON 下载；不合入常驻 Claude Code 设计，不修改 NewAPI，不主动发起真实模型、用量、刷新或授权测试。

## 发布结果

- Linux AMD64 已由 `container-native7-transfer1-r3` 切换到 `container-native7-capture-count-20261130`。
- 运行镜像：`sha256:2e335b2ecbb98b5e3c987ee1424912cd33319295e3350a3f4e293751a5a62dd6`。
- Go worker：`87428f922313fdfc99b4a33995d1507e24cea1d1007551878de187558a925b4b`。
- 两个账号均可接单；计数能力版本为 1，采样默认关闭，浏览器关闭。现存样本列表读取 HTTP 200。
- 账号凭据文件摘要及修订号前后一致；环境编号、主机名、网络配置、时区、语言、OS 与 Chromium 摘要保留。预期变化仅为 worker 文件摘要。
- 中央配置摘要未变；NewAPI 本地 `/api/status` 返回 HTTP 200 / success。没有重启或修改 NewAPI。
- 实际服务返回的管理页面与候选 HTML 的 SHA-256 一致，包含完整原始 JSON 下载入口。
- 最终切换窗口约 55.7 秒；旧容器、旧账号盘和旧版本保留，未删除生产数据。

## 验收范围

Mac 上既有浏览器/管理接口、虚构加密样本和 Go 并发准入测试已通过；Linux ARM64 Go 行为测试与 AMD64 编译已通过，本轮不重复。

本轮新增 Linux AMD64 实际镜像验收使用独立 Docker internal 网络及虚构 A/B，未挂载真实账号数据：

| 测试 | 结果 |
|---|---|
| Linux 自定义 private 目录升级及回滚 | 通过 |
| A/B 凭据、环境与主机名保留 | 通过 |
| 实际 worker 到量自动停止、额外请求不再入档 | 通过 |
| 容器重启后延续已用数量 | 通过 |
| A/B 采样与原始下载隔离 | 通过 |
| 下载保留覆盖前/最终头以及原始正文；逐字节摘要验证 | 通过 |
| 手动关闭采样 | 通过 |

证据：`evidence/capture-linux-release-acceptance.json`、`evidence/capture-production-deploy.json`、`evidence/capture-production-readonly.json`。证据目录不提交账号数据。

首次模拟出口检查失败；增加测试诊断后，完整闭网验收通过，没有修改生产网络检查逻辑。首次生产切换因独立升级命令缺少正式服务已有的 Docker 附加组而中止并恢复旧服务；两个账号均恢复可接单。修正为同一服务用户及已有附加组后完成发布，没有新增系统权限。`upgrade_accounts.py` 增加显式 private_folder 参数，以兼容 Linux 的数据目录，保留原 Mac 默认目录。

## 参数与构建关联

统一构建入口触发 OAuth 请求头、Go 模型请求头、正文 cc_version 三项关联提醒。与原生产清单比较，所有 `src/`、`image/`、`central/` 输入仅以下四项变化：

- `src/cmd/server/offline_capture_session.go`：持久计数、并发准入与停止原因。
- `src/cmd/server/offline_worker_entry.go`：模型请求共用归档，按组计数。
- `src/cmd/server/offline_account_info.go`：用量查询归组。
- `image/worker`：上述源码的新构建。

请求头策略、正文版本生成规则、中央二进制、Ubuntu 和 Chromium 均保留。未进行新的真实账号出站抓包，不把虚构请求验证当作官方订阅端点验收。

## 使用及限制

在账号管理卡片点击「采样」，填数量，开始；可手动停止，到量自动停止。样本详情提供脱敏预览及「下载完整原始 JSON」。下载明确不脱敏，会包含已捕获的请求头、正文与返回；缺失的历史阶段不会伪造补齐。单份导出超过 16 MiB 时明确报错，不截断冒充完整结果。

计数按 worker 请求组；同一组可包含多个 HTTP 交换。停止新增采样不取消已在途归档，也不取消原有独立的用量自动留样机制。此功能不包含浏览器、TLS 握手和网络探测采样。

源码归档见包含本文的 Git 提交；生产发布与源码推送分别记录。下一步由用户主动开启并发送真实请求检查页面；无需重新授权。采样历史索引/保留清理、备份保留精简、重置卡消费闭环仍是后续开发；一小时长任务与浏览器完整生命周期仍待专项验收。
