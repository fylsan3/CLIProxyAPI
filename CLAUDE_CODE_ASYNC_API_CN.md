# Claude Code 异步任务 API（2026-11-29）

## 本轮范围

用户要求：提交立即返回任务编号；专门程序查询状态、获取回复、按编号取消，并确认清理完成。用虚构账号集中验收，更新示例并推送 `claude`；不改生产和真实账号。

原同步 `/v1/claude-code/messages` 保留。异步接口使用同一个真实 CLI 执行通道，Go 独自刷新凭据；不改模型请求头、OAuth 请求、正文版本、NewAPI 或已有账号。

## 接口

使用 `Authorization: Bearer <CPA API 密钥>`，不是管理密钥。

| 操作 | 方法与路径 | 返回 |
|---|---|---|
| 提交 | `POST /v1/claude-code/tasks` | 202 + `id`，不等待模型完成 |
| 状态 | `GET /v1/claude-code/tasks/{id}` | 200 + 状态，不含回复正文 |
| 获取回复 | `GET /v1/claude-code/tasks/{id}/result` | 未结束 202；结束 200 + 完整 `result` |
| 取消 | `POST /v1/claude-code/tasks/{id}/cancel` | 未结束 202；已结束 200；可重复调用 |

提交 JSON：

```json
{"account":"a","prompt":"请只回复 OK","model":"你可用的模型名称"}
```

`model` 可省略。`account` 使用 Claude Code 面板中的内部账号标识。文本最多 64 KiB；不允许指定命令、环境变量、凭据或任意 CLI 参数。相同账号已有异步任务时返回 409，不自动排队；管理终端或其他调用占用 CLI 时，异步任务可能在 202 后进入 `failed`，通过状态及结果查看原因。

示例任务状态（字段节选）：

```json
{
  "id":"32位十六进制任务编号",
  "account":"a",
  "state":"running",
  "finished":false,
  "cleanup_complete":false,
  "cancel_requested":false,
  "error":null
}
```

状态包含 `starting`、`running`、`cleaning`、`succeeded`、`failed`、`cancelled`、`interrupted`、`unavailable`。`created_at`、`updated_at` 是 UTC Unix 秒时间戳。

- `cancel_requested=true` 仅表示取消指令已登记。
- **`finished=true` 且 `cleanup_complete=true` 才表示任务结束并确认清理完成。**
- 在进程启动前被拒绝/取消，也可返回清理完成，因为没有启动任务进程。
- 容器暂时不可访问：`unavailable`，清理仍为 false；后台继续观察，不虚报完成，不自动重放。
- 已确认对应容器停止、重启或被替换：旧进程不再存在，任务标为 `interrupted`，不重放。
- 取消与成功存在竞态：若已经结束，取消不会把成功结果改成取消。
- 任务执行失败的结果查询仍是 HTTP 200，实际失败在 `state` 和 `error`；HTTP 状态描述查询是否成功。
- 未知、已过期或不属于此 API 密钥的任务统一返回 404。不能将 404 视为已取消或清理完成。

普通断开提交/查询连接不会取消异步任务。显式取消不依赖反向代理传播客户端断线；代理仍需允许这些路径和方法。同步接口继续使用原来的断线取消行为。

## Python 使用

仅依赖 Python 标准库，配置测试端点的 `CPA_URL`、`CPA_API_KEY` 后：

```bash
# 立即打印任务编号并退出客户端；任务继续运行
python3 examples/claude_code_async_client.py submit --account a --message '请只回复 OK'

python3 examples/claude_code_async_client.py status 任务编号
python3 examples/claude_code_async_client.py result 任务编号

# 等待正常结束，打印完整回复
python3 examples/claude_code_async_client.py wait 任务编号

# 按编号取消，并一直等到清理完成确认
python3 examples/claude_code_async_client.py cancel 任务编号 --wait
```

程序内调用：

```python
import os
from examples.claude_code_async_client import ClaudeTasksClient

client = ClaudeTasksClient(os.environ['CPA_URL'], os.environ['CPA_API_KEY'])
task = client.submit(account='a', prompt='请只回复 OK')
task_id = task['id']                 # 立即保存到自己的程序状态
print(client.status(task_id))
reply = client.wait(task_id)         # 也可以稍后在另一进程查询
if reply['state'] == 'succeeded':
    print(reply['result']['result'])
else:
    print(reply['state'], reply.get('error'))
```

实际程序的“停止”按钮：

```python
client.cancel(task_id)
receipt = client.wait(task_id)
assert receipt['finished'] and receipt['cleanup_complete']
print(receipt['state'])  # 可能是 cancelled，或取消到达前已经结束的状态
```

`wait()` 默认本地等待上限 7500 秒，不缩短服务的两小时执行上限；等待超时不会自动取消。示例不自动重试提交，以免提交响应丢失时创建重复任务。

## 权限、容量与保存范围

- 各任务绑定提交时通过中央鉴权的 API 调用方，私有控制通道仅传其摘要，不传 API 密钥。其他密钥不能查看、取回或取消此任务；同一密钥的程序实例可以操作。更换密钥后不能自动读取旧密钥任务。
- 后台观察期间一直保持账号维护占用；确认清理完成才释放。失败时不会转到其他容器或宿主机执行。
- 任务记录现已保存到**账号控制器的私有 SQLite 数据库**，容器端也保存完成回执，见 `CLAUDE_CODE_TASK_RECOVERY_CN.md`。最多 128 条、结果总量约 32 MiB、完成记录最多保留 24 小时；容量清理可能提前移除最早完成记录。调用方应及时保存结果。
- 控制器重启会恢复原任务索引、取消意图和已完成回复；未完成任务只对账查询/取消，不重放。无法确定原任务状况时保持 `unavailable` 和清理未确认。
- 通过 `submit --save-id task.id` 保存编号；重启后使用 `resume --id-file task.id` 或 `cancel --id-file task.id --wait`。容量清理后的 404 仍不能当作清理证明。
- 此 API 沿用当前 CLI 文本、非流式、无 API 文件/Shell 工具的范围。官方 CLI 版本仍固定为 2.1.331。

## 验证入口

- `python3 -B -m unittest discover -s tests -p claude_async_test.py -v`
- `CPA_ASYNC_TEST_ONLY=1 python3 -B tests/claude_code_integration.py`
- 集中报告：`evidence/claude-code-build/async-test-report.json`。

只测新增异步链路；旧浏览器测试不重跑。虚构 A/B 使用真实官方 CLI 加本地模拟模型回复。真实订阅兼容、一小时跨令牌到期、目标 Linux 宿主机、浏览器授权/验证/回调和重置卡仍待后续检查。

## 本轮实测结果

- 5 项本地协调测试通过：权限、取消与清理确认、失联不误报、记录过期/容量、容器重启。
- 10 项集成记录通过：Mac 中央服务 + Ubuntu ARM64 的真实 CLI 2.1.331 + 虚构 A/B + 本地模拟上游。
- 模拟上游延迟 20 秒时，提交用时约 0.006 秒返回任务编号。
- 不同有效 API 密钥的状态/回复/取消均被拒绝；未知编号返回 404。
- 取消、崩溃、重启后核对无残留 CLI；重启不重放，虚构 Go 凭据散列保持一致；B 可正常完成回复。
- 当前测试镜像：`sha256:b31a3a1eb72cbab938cf121ce4e677ff303b39131bf33d149ad08a6af36d53d7`。
- Mac/Linux ARM64 中央程序编译成功；本轮实际中央运行于 Mac，未验证目标 Linux 服务器。原 Go worker 散列保持不变。
- 未部署生产、未访问真实账号、未改 NewAPI。源码推送结果以 Git 记录为准。
