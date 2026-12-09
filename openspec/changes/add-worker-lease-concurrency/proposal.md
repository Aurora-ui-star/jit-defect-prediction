# 提案：worker 租约与多进程安全

## Why

离线 worker 目前假设「只有一个进程」：`_claim` 先 `SELECT` 再 `UPDATE`，两个 worker
同时挑中同一任务会双双执行；进程崩溃后 `RUNNING` 任务只能靠「启动时全表复位」清理，
多 worker 部署时会互相抢走对方正在跑的任务。用户数上来以后，一个 worker 排队太慢，
必须允许多开。

## What Changes

- `repository` 增加 `worker_id`、`lease_until`、`attempts` 三个字段（迁移 `0029_worker_lease`）
- 领取改为「条件 UPDATE」：只有 `status` 仍是 `QUEUED` 时才能改成功，抢不到就换下一个
- 执行期间每 15 秒续租一次，租约 5 分钟
- 启动回收只处理「租约已过期」的任务，不再全表复位
- 同一任务最多尝试 3 次，超过判 `FAILED`，避免反复崩溃拖住队列

## Capabilities

- 修改 `analysis-pipeline`：新增「任务领取与租约」要求

## Impact

- 后端：`backend/app/offline/worker.py`、`backend/app/models/repository.py`、迁移 `0029`
- 部署：多个 worker 可以同时连同一个库；不需要额外中间件
