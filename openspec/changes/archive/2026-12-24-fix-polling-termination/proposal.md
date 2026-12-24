## Why

集成测试（《韦东川-集成测试》BUG-03）发现：仓库管理页的进度轮询只有
「列表中没有 QUEUED / RUNNING 的仓库」这一个终止条件。

当某个仓库永久停在 `QUEUED`（任务队列无人消费、解析中途中断），该条件永远不成立，
页面会一直每 2 秒请求一次 `GET /repositories?page=1&size=20`，用户不关页面就不停。
实测停留 1 分钟约 30 次请求；本机 id=1 已停在 QUEUED，打开该页即持续刷。

## What Changes

- `utils/repositories.ts` 新增 `POLL_MAX_DURATION_MS`（默认 10 分钟）与
  由它推导的 `POLL_MAX_TIMES`；
- 仓库管理页的轮询在触发次数达到上限后停止，状态文案改为
  「自动刷新已停止，可点「刷新列表」查看最新状态」；
- 点击「刷新列表」重置计数并恢复轮询，避免用户只能靠反复手点；
- 补前端测试：到达上限后不再注册定时器、不再发请求；手动刷新后恢复轮询。

## Capabilities

### New Capabilities

- 无

### Modified Capabilities

- `repository-analysis`：新增「进度轮询的超时终止」要求

## Impact

- 前端：`frontend/src/pages/RepositoryListPage.tsx`、`frontend/src/utils/repositories.ts`
- 不影响后端接口与响应结构；正常完成的仓库仍在全部进入终态时立即停止轮询
- 队列长期无人消费的根因（多进程模式下 worker 未启动）不在本次范围，另见后端缺陷
