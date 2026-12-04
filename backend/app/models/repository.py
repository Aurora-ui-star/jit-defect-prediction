"""repository —— 仓库信息与分析任务状态。"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Float, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, BigIntPK
from app.models.feature_vector import FeatureSet

if TYPE_CHECKING:
    from app.models.commit import Commit


class TaskStatus(StrEnum):
    """离线分析任务状态。"""

    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    DONE = "DONE"
    FAILED = "FAILED"
    #: 用户主动取消；已入库的数据保留，worker 不再继续该任务
    CANCELED = "CANCELED"


class AnalysisStage(StrEnum):
    """分析过程中可被外部观测到的阶段。

    只暴露**用户可理解**的粗粒度阶段，不细到每个提交。前端据此给出
    「正在克隆 / 正在解析提交」这类文案，配合 `progress_done/total` 出百分比。
    """

    CLONE = "CLONE"
    PARSE = "PARSE"
    # 解析之后的阶段由分析管线写入，让进度条在特征/语义等长耗时阶段仍有反馈
    LABEL = "LABEL"
    FEATURE = "FEATURE"
    SEMANTIC = "SEMANTIC"
    TRAIN = "TRAIN"
    PREDICT = "PREDICT"


class Repository(Base):
    """一个待分析或已分析的公开 Git 仓库。"""

    __tablename__ = "repository"
    __table_args__ = (UniqueConstraint("url", name="uq_repository_url"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    #: 用户可见的独立序号；与数据库主键解耦，删除仓库后也不复用、不重排。
    sequence_no: Mapped[int | None] = mapped_column(Integer, unique=True, index=True)
    url: Mapped[str] = mapped_column(String(255), nullable=False)
    default_branch: Mapped[str | None] = mapped_column(String(100))
    max_commits: Mapped[int] = mapped_column(Integer, nullable=False, default=2000)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default=TaskStatus.QUEUED.value)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    last_analyzed_at: Mapped[datetime | None] = mapped_column(DateTime)
    stage: Mapped[str | None] = mapped_column(String(20))

    # ---- 分析进度（任务 8.11） ----
    # 这三个字段由 worker 在分析过程中持续写入，供 API-02 返回真实进度。
    # 之所以要落库而不是只打日志：worker 是独立进程，前端只能通过接口读库。
    stage: Mapped[str | None] = mapped_column(String(20))
    progress_done: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    progress_total: Mapped[int | None] = mapped_column(Integer)
    progress_updated_at: Mapped[datetime | None] = mapped_column(DateTime)

    # ---- 仓库级缺陷阈值（二分类） ----
    # 为空时沿用全局设置 JIT_DEFECT_THRESHOLD（默认 0.5）；
    # 修改后由接口重算该仓库存量预测的风险等级。
    defect_threshold: Mapped[float | None] = mapped_column(Float)

    # ---- 接入时选定的特征集 ----
    # 用户在接入仓库时就要决定这个仓库用哪套特征训练，之后的训练页与数据集页
    # 只提供这一套（及其子集），避免同一个仓库的训练结果口径不一。
    # 存字符串而不是枚举：老数据回填为 kamei14，且新增特征集时不必改表结构。
    feature_set: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default=FeatureSet.KAMEI14.value,
        server_default=FeatureSet.KAMEI14.value,
    )

    commits: Mapped[list[Commit]] = relationship(
        back_populates="repository", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Repository id={self.id} url={self.url!r} status={self.status}>"
