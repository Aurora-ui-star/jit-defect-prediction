## Why

`add-repo-ingestion` 的 worker 在领取任务时会先把状态置为 `RUNNING` 并提交。若进程崩溃、被强杀或机器重启，该仓库会**永久停在 `RUNNING`**：`register_repository()` 对 `RUNNING` 一律抛出 `REPO_ALREADY_ANALYZING`(409)，系统没有任何重排路径——任务再也跑不起来，与 NF-3「离线分析任务失败后可重试」的意图直接冲突。

## What Changes

- 向 `repository-analysis` 能力域新增「中断任务的恢复」需求：worker 启动时把残留的 `RUNNING` 任务视为上次执行中断并复位为 `QUEUED`。
- 在 worker 启动流程中执行一次恢复，并记录复位条数。
- 不新增表或字段，复位只改 `repository.status`。

## Capabilities

### New Capabilities
- 无

### Modified Capabilities
- `repository-analysis`: 新增「中断任务的恢复」需求

## Impact

- 依赖 D23 已约定的**单 worker 部署**：worker 刚启动时不可能有真正在执行的任务，因此 `RUNNING` 必然是上次中断的残留。
- 复位后的重复执行由「仓库 + 提交哈希」幂等键兜底，不会产生重复提交（NF-3）。
- 若将来改为多 worker，需改为基于 `started_at` 心跳或超时的回收策略，届时另起变更。
