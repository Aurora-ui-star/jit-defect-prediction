## Context

`add-repo-ingestion` 的 worker 在 `_claim()` 中把任务置为 `RUNNING` 并提交；进程中断后该状态无人回收，`register_repository()` 会永久返回 `REPO_ALREADY_ANALYZING`。行为契约见本变更的 `specs/repository-analysis/`。

## Decisions

### D24：以「worker 启动复位」实现中断回收

worker 启动时执行一次 `UPDATE repository SET status='QUEUED' WHERE status='RUNNING'`，并记录复位条数。

**理由**：①D23 已约定**单 worker 部署**——worker 刚启动时不可能有真正在执行的任务，因此 `RUNNING` 必然是上次崩溃的残留；②不新增 `started_at` 列，避免又一次迁移；③复位后的重复执行由「仓库 + 提交哈希」幂等键兜底，不会产生重复数据（NF-3）。

**备选**：加 `started_at` + 超时回收——被否，当前单 worker 下没有收益，多 worker 时再引入；在 API-01 中允许「强制重排」——被否，把运维风险转嫁给用户。

## Risks / Trade-offs

- **多 worker 部署时会误伤**：若将来同时运行多个 worker，A 启动时会把 B 正在执行的任务复位，导致重复执行。缓解：D23 明确单 worker；改为多 worker 时必须替换本策略。
- **复位后重复执行**：会重跑克隆（目录已存在则复用）与解析，幂等键保证不产生重复提交，但会消耗一次计算。
