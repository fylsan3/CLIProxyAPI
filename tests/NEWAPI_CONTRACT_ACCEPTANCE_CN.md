# 2026-12-01 NewAPI 适配联调

本次只修改管理凭据列表的非秘密元数据投影，不修改执行器、OAuth、请求头、cc_version、凭据和生产。单账号启停功能已另以 6d2531ed 推送 master。

新增投影：subscription 的 subscription_type / plan_type / rate_limit_tier；last_refresh、access_token_expires_at、next_refresh、renewal_state、refresh_error、requires_sign_in。来源均为账号控制器已有 worker health。令牌和任意未允许的 subscription 字段不导出。

`newapi_contract_local.py --cpa <本地中央候选> --newapi <本地NewAPI候选>` 启动独立 SQLite、临时空凭据目录和本地 Unix socket 虚构 A/B 控制器。脚本退出关闭所有测试进程，日志留在系统临时目录。只使用本机地址；不加载现有账号、不运行容器浏览器、不访问真实模型。

实测 12 项通过：账号清单、保存档位、令牌到期信息、秘密字段过滤、额度缓存、模型列表、A 启停不影响 B、一次手动额度刷新、控制器故障时保留缓存并显示错误、旧 4 秒上限以上的慢响应恢复、NewAPI→CPA→虚构控制器回复、用量队列关联。

虚构回复 FICTIONAL_OK，A 统计请求 1、失败 0、输入 11、输出 7；B 无模型请求。此测试验证管理与调度接口契约，不等于真实订阅协议或生产部署验收。NewAPI 配套修改及未解决边界记录在它的 `CPA_INTEGRATION_REVIEW_20261127.md` 的 2026-12-01 章节。

注意：NewAPI 轮休中再次从 CPA 停用的所有权冲突，以及多个 NewAPI 竞争同一 CPA 消费队列的问题仍需单独设计；本轮不改轮休策略和队列协议。


## 中央程序单独构建与发布核验（2026-12-01）

统一构建入口新增 `build.py --central-only --arch amd64 --output <工作副本外路径>`：仅编译 Linux 中央程序，先核对冻结源码与 overlay，并触发 OAuth 请求头、执行器请求头、cc_version 三项联动提醒。不会生成或替换 worker、镜像、浏览器或现有发布清单。

本轮产物 SHA-256：`125508901cf9c5c09cb2e32e1bef34010c64e8b3db681a72298e5fe01ff0ec1a`。目标 Linux 上以专用中央用户、现有网络限制、虚构账号与空凭据目录启动，验证 last_refresh、expires 的投影与 subscription 字段白名单；额外放入的虚构令牌未导出。

发布保护检查遇到 Docker Mounts 返回顺序变化时触发过自动回退。只读重复检查复现不同原始顺序，按挂载路径排序后的完整内容摘要一致，Docker 无容器重启事件；发布校验据此改为排序后逐项比较，不移除镜像、容器编号、启动时间和挂载内容校验。回退和重试均不重建账号容器。该故障属于发布核验的误判，不是账号环境变化。


最终发布：`/opt/cpa/releases/container-native7-metadata-20261201`，中央二进制摘要与上述产物一致。两个账号均可接单，NewAPI 已同步 last_refresh / access_token_expires_at / renewal_state；均无 next_refresh（当前没有安排失败重试）。两个账号的 saved subscription 元数据为空，本轮不向上游补查；现有 profile/历史观测档位仍由 NewAPI 按原逻辑显示。

容器编号、镜像、启动时间、挂载及凭据修订号核对一致，中央配置和账号元数据保持，NewAPI PID 不变且采集继续开启。成功重试的维护窗口 58.73 秒，人工模型调用和主动账号/用量/凭据刷新均为 0。重启会重置 CPA 自身按进程累计的计数；NewAPI 已落库统计不因这次中央重启清空。首次保护回退有额外短暂服务切换，未将其计入成功重试的窗口。
