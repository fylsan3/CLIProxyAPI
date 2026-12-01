# 2026-12-01 NewAPI 适配联调

本次只修改管理凭据列表的非秘密元数据投影，不修改执行器、OAuth、请求头、cc_version、凭据和生产。单账号启停功能已另以 6d2531ed 推送 master。

新增投影：subscription 的 subscription_type / plan_type / rate_limit_tier；last_refresh、access_token_expires_at、next_refresh、renewal_state、refresh_error、requires_sign_in。来源均为账号控制器已有 worker health。令牌和任意未允许的 subscription 字段不导出。

`newapi_contract_local.py --cpa <本地中央候选> --newapi <本地NewAPI候选>` 启动独立 SQLite、临时空凭据目录和本地 Unix socket 虚构 A/B 控制器。脚本退出关闭所有测试进程，日志留在系统临时目录。只使用本机地址；不加载现有账号、不运行容器浏览器、不访问真实模型。

实测 12 项通过：账号清单、保存档位、令牌到期信息、秘密字段过滤、额度缓存、模型列表、A 启停不影响 B、一次手动额度刷新、控制器故障时保留缓存并显示错误、旧 4 秒上限以上的慢响应恢复、NewAPI→CPA→虚构控制器回复、用量队列关联。

虚构回复 FICTIONAL_OK，A 统计请求 1、失败 0、输入 11、输出 7；B 无模型请求。此测试验证管理与调度接口契约，不等于真实订阅协议或生产部署验收。NewAPI 配套修改及未解决边界记录在它的 `CPA_INTEGRATION_REVIEW_20261127.md` 的 2026-12-01 章节。

注意：NewAPI 轮休中再次从 CPA 停用的所有权冲突，以及多个 NewAPI 竞争同一 CPA 消费队列的问题仍需单独设计；本轮不改轮休策略和队列协议。
