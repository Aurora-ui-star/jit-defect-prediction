# analysis-pipeline 变更

## ADDED Requirements

### Requirement: 任务领取与租约

worker SHALL 以原子方式领取待分析任务，并在执行期间持有租约。

- 领取时 MUST 用「状态仍为 QUEUED」作为更新条件，保证同一任务只被一个 worker 拿到；
- 执行期间 MUST 定期续租，租约到期前不得被其它 worker 回收；
- 回收 MUST 只处理租约已过期的任务，仍在租约内的任务不得重置；
- 同一任务重试次数 MUST 有上限，超过后判为失败；
- 任务结束后 MUST 清空租约字段，便于追踪下一次执行。

#### Scenario: 两个 worker 同时领取

- **WHEN** 队列里只有一个 `QUEUED` 任务，两个 worker 同时尝试领取
- **THEN** 只有一个 worker 能把状态改成 `RUNNING`，另一个拿到 `None` 或下一个任务

#### Scenario: 租约到期才回收

- **WHEN** 一个任务处于 `RUNNING`，租约还有 1 分钟
- **THEN** 启动回收不会动它

#### Scenario: 租约过期后重新入队

- **WHEN** 一个 `RUNNING` 任务的租约已过期，且重试次数未达到上限
- **THEN** 该任务回到 `QUEUED`，租约与 worker 标识被清空

#### Scenario: 重试次数用尽

- **WHEN** 租约过期的任务重试次数已达到上限
- **THEN** 任务被标记为 `FAILED`，不再回到队列
