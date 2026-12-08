"""训练执行器：从 `training_job` 队列表领取任务并执行。

启动方式（与离线 worker 并列）：

    python -m app.offline.train_worker --poll 5

API 侧设 `JIT_TRAINING_EXECUTION=queue` 后，`POST /repositories/{id}/train`
只入队不执行；前端仍然轮询 `GET /training-batches/{batch_id}`，无需改动。
"""

from __future__ import annotations

import argparse
import logging
import os
import socket

from app.services.training_jobs import run_forever

logger = logging.getLogger(__name__)

EXECUTOR_ID = f"{socket.gethostname()}-{os.getpid()}"


def main() -> None:  # pragma: no cover - 入口脚本
    parser = argparse.ArgumentParser(description="JIT 训练执行器（领取 training_job 队列）")
    parser.add_argument("--poll", type=float, default=5.0, help="空队列时的轮询间隔（秒）")
    parser.add_argument("--once", action="store_true", help="只处理一个任务后退出")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.once:
        from app.db.session import SessionLocal
        from app.services.training_jobs import recover_expired_jobs, run_pending_once

        with SessionLocal() as session:
            recover_expired_jobs(session)
            worked = run_pending_once(session, executor_id=EXECUTOR_ID)
        logger.info("训练执行器单次运行结束：%s", "处理了 1 个任务" if worked else "队列为空")
        return

    run_forever(executor_id=EXECUTOR_ID, poll_seconds=args.poll)


if __name__ == "__main__":  # pragma: no cover
    main()
