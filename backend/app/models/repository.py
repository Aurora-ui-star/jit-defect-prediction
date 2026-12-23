"""repository —— 仓库信息与分析任务状态。"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, BigIntPK
from app.models.feature_vector import FeatureSet


def _default_feature_sets() -> list[str]:
    """新仓库默认只开 Kamei 14 维：这是最稳的一档，也是原先唯一能直接训练的。"""
    return [FeatureSet.KAMEI14.value]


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
    __table_args__ = (UniqueConstraint("owner_id", "url", name="uq_repository_owner_url"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    #: 归属账号。接口层写入时必填；历史上已存在的数据由迁移 0028 回填。
    #: 列本身保持可空，是为了让 worker 等无登录上下文的内部链路仍能读写，
    #: 归属校验由接口层与仓储层的作用域函数统一把关。
    owner_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("user.id", ondelete="CASCADE"), index=True
    )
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

    # ---- worker 租约（P1 并发）----
    # 多个 worker 抢同一个仓库时，靠「原子领取 + 租约」保证只有一个在跑；
    # worker 崩溃后租约过期，任务才会被别的 worker 重新领取。
    worker_id: Mapped[str | None] = mapped_column(String(64))
    lease_until: Mapped[datetime | None] = mapped_column(DateTime)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")

    # ---- 仓库级缺陷阈值（二分类） ----
    # 为空时沿用全局设置 JIT_DEFECT_THRESHOLD（默认 0.5）；
    # 修改后由接口重算该仓库存量预测的风险等级。
    defect_threshold: Mapped[float | None] = mapped_column(Float)

    # ---- 接入时选定的特征集（可多选）----
    # 用户在接入仓库时决定这个仓库能用哪几套特征训练，之后的训练页与数据集页
    # 只提供这几套，避免同一个仓库的训练结果口径不一。
    # 多选而不是单选：同时选「仅 14 维」和「14 维 + 语义」，就能在同一个仓库上
    # 做消融对比，比接入两个一模一样的仓库干净得多。
    # 存 JSON 数组而不是逗号分隔：读出来直接是列表，不用在每个调用点拆字符串。
    # 不设 server_default：MySQL 不接受 JSON 列的字面量默认值，跨库可移植的写法是
    # 建表/迁移时不给默认值，由 Python 侧 default 与迁移里的回填负责。
    feature_sets: Mapped[list[str]] = mapped_column(
        JSON,
        nullable=False,
        default=_default_feature_sets,
    )

    # ---- 跳过 SZZ 缺陷标注 ----
    # 为真时离线分析只做克隆、解析与特征提取，不写缺陷标签；
    # 提交的缺陷引入标记保持为空，样本为空因而不会训练模型。
    skip_labeling: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )

    commits: Mapped[list[Commit]] = relationship(
        back_populates="repository", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Repository id={self.id} url={self.url!r} status={self.status}>"
