## Context

训练链路现在有三段耦合在一个函数里：校验配置、准备样本、执行训练。API 的
`POST /repositories/{id}/train` 直接 `threading.Thread(...)` 起线程，进程重启就丢；
同时也没有全库维度的并发限制。

## Goals / Non-Goals

**Goals**

- 训练任务可持久化，进程重启后能继续被领取。
- 并发可控：同一账号与全库各设上限，超出明确返回 409。
- 执行器与 API 解耦：`thread`（默认）与 `queue` 两种模式共用同一张任务表。
- 失败可观测：任务保留重试次数、执行器、错误信息与时间戳。

**Non-Goals**

- 不做优先级、排队位置提示、取消运行中任务（P3 再说）。
- 不引入 Redis / Celery，锁与队列都落在 MySQL 单库。
- 本次只让「仓库训练」走队列；数据集训练与全局训练仍在线程里，后续按同样模式接。

## Decisions

1. **一张表两种模式**：线程模式也写 `training_job`（状态直接 SUCCEEDED/FAILED），队列模式
   由执行器领取。好处是观测口径统一，切换只需改 `JIT_TRAINING_EXECUTION`。
2. **领取用条件 UPDATE**，而非 `SELECT ... FOR UPDATE SKIP LOCKED`：SQLite 不支持后者，
   条件更新在两种数据库上语义一致，冲突时 `rowcount` 为 0，重试即可。
3. **租约 5 分钟 + 重试 3 次**：与 P1 的 worker 租约保持同一口径；过期任务回队列，
   超过重试次数判 FAILED 并写「执行器失联」。
4. **队列执行时重算准备数据**：`execute_batch(batch_id)` 从 `model_run.config` 恢复配置、
   从 `repository` 取仓库、重跑 `_prepare`，避免把大对象序列化进任务表。
5. **并发上限按账号 + 全库**：账号上限 2（`training_max_per_owner`）、全库上限 4
   （`training_max_concurrent`）；上限判断在入队前，避免建了批次却排不上。

## Risks

- 线程模式与队列模式混用同一仓库时，既有的「同仓库只允许一个批次」检查仍然生效。
- 队列模式下若执行器未启动，批次会停在 PENDING；前端轮询会一直显示「等待执行」，
  需要部署文档写明必须同时启动执行器。

## Migration

1. 建 `training_job` 表（`0030_training_job`），无数据回填。
2. 默认 `JIT_TRAINING_EXECUTION=thread`，行为不变。
3. 需要多进程部署时改成 `queue` 并启动 `python -m app.offline.train_worker --poll 5`。
