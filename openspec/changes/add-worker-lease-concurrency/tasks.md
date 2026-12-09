# Tasks

## 1. 数据与模型

- [x] 1.1 `backend/app/models/repository.py` 增加 `worker_id`、`lease_until`、`attempts`
- [x] 1.2 新增迁移 `backend/alembic/versions/0029_worker_lease.py`（`down_revision="0028_tenant_owner"`）

## 2. worker 行为

- [x] 2.1 `_claim` 改为条件 UPDATE，抢不到重试，最多 5 轮
- [x] 2.2 新增 `_start_heartbeat`：每 15 秒续租，任务结束时停止
- [x] 2.3 `recover_interrupted_tasks` 只回收租约过期的任务；重试次数用尽判 `FAILED`
- [x] 2.4 任务结束调用 `_release` 清空 `worker_id` / `lease_until`

## 3. 验证

- [x] 3.1 新增 `backend/tests/test_worker_lease.py`：领取标记、连续领取、空队列、过期回收、重试用尽、释放
- [x] 3.2 `pytest` 全量通过；`ruff check` / `ruff format --check` 通过
- [x] 3.3 迁移在空 SQLite 与现有 MySQL 上 `upgrade head` 通过，`alembic heads` 单头 `0029_worker_lease`
- [x] 3.4 `openspec validate add-worker-lease-concurrency --strict` 通过
