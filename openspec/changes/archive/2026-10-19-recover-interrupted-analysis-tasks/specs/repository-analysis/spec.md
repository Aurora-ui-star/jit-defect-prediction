## ADDED Requirements

### Requirement: 中断任务的恢复

系统 SHALL 在离线 worker 启动时，把残留的 `RUNNING` 任务视为上次执行中断并复位为 `QUEUED`，使该仓库能够被重新分析。

#### Scenario: worker 启动时复位中断任务
- **WHEN** worker 启动，且存在任务状态为 `RUNNING` 的仓库（上次执行中断）
- **THEN** 系统把这些仓库复位为 `QUEUED`，并在本轮轮询中重新执行

#### Scenario: 没有中断任务
- **WHEN** worker 启动，且不存在 `RUNNING` 的仓库
- **THEN** 系统不做任何修改，直接进入轮询

#### Scenario: 复位后重复执行不产生重复数据
- **WHEN** 被复位的中断任务重新执行
- **THEN** 受益于「仓库 + 提交哈希」的幂等键，不产生重复提交记录
