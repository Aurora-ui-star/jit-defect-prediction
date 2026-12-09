"""TrainingJob —— 训练任务队列（P2）。

训练曾经直接跑在 API 进程的 daemon 线程里：进程一重启任务就丢，多账号同时训练会
互相抢 CPU。这里把「谁来跑」抽出来：

- API 只负责建批次 + 入队（写一行 `training_job`），立即返回 batch_id；
- 执行器（`python -m app.offline.train_worker` 或线程模式）领取任务，跑完改状态；
- 领取靠条件 UPDATE + 租约，和 worker 分析任务同一套思路。

`batch_id` 与 `model_run.batch_id` 一致，前端轮询接口不需要改。
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, BigInteger, DateTime, ForeignKey, Index, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, BigIntPK


class TrainingJob(Base):
    """一次训练任务：仓库训练（repo）、数据集训练（dataset）或全局训练（global）。"""

    __tablename__ = "training_job"
    __table_args__ = (
        Index("ix_training_job_status_created", "status", "created_at"),
        Index("ix_training_job_owner", "owner_id"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    batch_id: Mapped[str] = mapped_column(String(36), nullable=False, unique=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING")
    owner_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    repository_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("repository.id", ondelete="CASCADE"), nullable=True
    )
    dataset_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("dataset.id", ondelete="CASCADE"), nullable=True
    )
    payload: Mapped[dict | None] = mapped_column(JSON)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    executor_id: Mapped[str | None] = mapped_column(String(64))
    lease_until: Mapped[datetime | None] = mapped_column(DateTime)
    error: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)

    def __repr__(self) -> str:  # pragma: no cover - 调试用
        return f"<TrainingJob {self.batch_id} {self.kind} {self.status}>"
