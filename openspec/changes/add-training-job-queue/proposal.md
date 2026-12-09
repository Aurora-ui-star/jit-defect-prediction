# 训练任务队列（P2）

## Why

训练目前跑在 API 进程的 daemon 线程里：进程一重启任务就丢，多账号同时点「开始训练」会
一起抢 CPU，而且没有全局视角的并发上限——一个人连点两下就能把机器占满。并发设计
（`docs/并发与多租户设计方案.md`）把这一步列为 P2，前置的账号隔离（P0）与 worker 租约
（P1）已经落地。

## What Changes

- 新增 `training_job` 表：入队时写一行（`batch_id`、类型、账号、仓库/数据集、状态、重试次数、租约）。
- API 建批次后统一入队；`JIT_TRAINING_EXECUTION=queue` 时不启线程，交给
  `python -m app.offline.train_worker` 领取执行，`thread` 模式仍是默认（兼容本地与测试）。
- 新增并发上限：同一账号最多 2 个、全库最多 4 个活动任务，超出返回
  `409 TRAINING_CONCURRENCY_LIMIT`。
- 执行器按「条件 UPDATE」领取任务，带 5 分钟租约；租约过期自动回队列，重试 3 次后判失败。
- `training_batches.execute_batch(batch_id)` 支持从数据库恢复配置与仓库重放训练，供执行器调用。

## Impact

- 受影响的规范：`model-training`（新增「训练任务入队与并发上限」「训练执行器领取与租约」）。
- 受影响的代码：`backend/app/models/training_job.py`、`backend/app/services/training_jobs.py`、
  `backend/app/services/training_batches.py`、`backend/app/offline/train_worker.py`、
  `backend/app/core/{config,errors}.py`、迁移 `0030_training_job`。
- 兼容性：默认线程模式行为不变；队列模式需要额外启动一个执行器进程。
