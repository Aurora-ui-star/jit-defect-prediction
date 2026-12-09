# 任务清单

## 1. 数据模型与迁移

- [x] 1.1 新增 `backend/app/models/training_job.py`（批次标识、类型、账号、仓库/数据集、状态、重试次数、执行器、租约、错误、时间戳）并在 `app/models/__init__.py` 注册
- [x] 1.2 新增迁移 `backend/alembic/versions/0030_training_job.py`（建表 + 状态/账号索引，`down_revision="0029_worker_lease"`）

## 2. 队列服务

- [x] 2.1 新增 `backend/app/services/training_jobs.py`：`enqueue_job` / `claim_job`（条件 UPDATE + 租约）/ `finish_job` / `recover_expired_jobs` / `check_concurrency`
- [x] 2.2 并发上限常量：租约 300 秒、最大重试 3 次；账号上限与全库上限读配置
- [x] 2.3 新增 `training_batches.execute_batch(batch_id)`，从数据库恢复配置与仓库后重放训练

## 3. 接口与执行器

- [x] 3.1 `training_batches.start_training` 入队并检查并发上限，`thread` 模式保持原行为
- [x] 3.2 `queue` 模式下不启动线程，直接返回批次，交由执行器处理
- [x] 3.3 新增 `backend/app/offline/train_worker.py`（`--poll`、`--once`），支持单次与常驻
- [x] 3.4 `backend/app/core/config.py` 新增 `training_execution` / `training_max_per_owner` / `training_max_concurrent`；`errors.py` 新增 `TRAINING_CONCURRENCY_LIMIT`（409）

## 4. 测试

- [x] 4.1 新增 `backend/tests/test_training_jobs.py`：入队写 PENDING、领取改 RUNNING + 租约、重复领取、空队列、成功/失败收尾、过期回收、重试用尽、健康任务不回收、账号与全库上限
- [x] 4.2 `backend/tests/test_error_catalog.py` 错误码数量同步为 33
- [x] 4.3 相关测试通过：`tests/test_training_jobs.py`、`tests/test_api_training.py`、`tests/test_worker_lease.py`、`tests/test_error_catalog.py`

## 5. 验证

- [x] 5.1 `alembic heads` 单头 `0030_training_job`，MySQL 上 `upgrade head` 通过
- [x] 5.2 `ruff check` 与 `ruff format --check` 通过
- [x] 5.3 `openspec validate add-training-job-queue --strict` 通过
