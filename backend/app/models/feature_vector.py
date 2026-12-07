"""feature_vector —— 每个提交的 Kamei 14 维代码变更度量元。

字段命名 f1_..f14_ 与《产品设计文档》「1.2 特征工程与样本构建」一致。
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, BigIntFK, BigIntPK

if TYPE_CHECKING:
    from app.models.commit import Commit


class FeatureSet(StrEnum):
    """特征集类型：仅专家特征、仅代码语义，或两者组合。"""

    KAMEI14 = "kamei14"
    #: 仅语义：模型输入只有代码语义向量各维，不喂 Kamei 14 维
    SEMANTIC = "semantic"
    KAMEI14_SEMANTIC = "kamei14+semantic"


FEATURE_NAMES: tuple[str, ...] = (
    "f1_ns",
    "f2_nd",
    "f3_nf",
    "f4_entropy",
    "f5_la",
    "f6_ld",
    "f7_lt",
    "f8_fix",
    "f9_ndev",
    "f10_age",
    "f11_sexp",
    "f12_rexp",
    "f13_exp",
    "f14_nuc",
)

FEATURE_LABELS: dict[str, str] = {
    "f1_ns": "NS 修改子系统数",
    "f2_nd": "ND 修改目录数",
    "f3_nf": "NF 修改文件数",
    "f4_entropy": "Entropy 变更熵",
    "f5_la": "LA 新增代码行数",
    "f6_ld": "LD 删除代码行数",
    "f7_lt": "LT 变更前文件行数",
    "f8_fix": "FIX 是否为修复提交",
    "f9_ndev": "NDEV 参与开发者数",
    "f10_age": "AGE 文件平均年龄（天）",
    "f11_sexp": "SEXP 子系统经验",
    "f12_rexp": "REXP 近期经验",
    "f13_exp": "EXP 总体经验",
    "f14_nuc": "NUC 修改文件的唯一变更次数",
}

#: 完整标签 -> 列名；历史缓存和外部调用可能直接传完整标签。
FEATURE_LABEL_TO_COLUMN: dict[str, str] = {
    label: column for column, label in FEATURE_LABELS.items()
}

#: 归因模块可能使用短名（``LA`` / ``NF``）作为特征名；这里统一反查到列名。
FEATURE_SHORT_TO_COLUMN: dict[str, str] = {
    label.split(" ", 1)[0]: column for column, label in FEATURE_LABELS.items()
}


def resolve_feature_column(name: str) -> str | None:
    """把列名、完整标签或短名解析为 ``feature_vector`` 列名。"""
    if name in FEATURE_LABELS:
        return name
    if name in FEATURE_LABEL_TO_COLUMN:
        return FEATURE_LABEL_TO_COLUMN[name]
    return FEATURE_SHORT_TO_COLUMN.get(name)


def feature_label(name: str) -> str:
    """把列名或短名统一成展示标签；无法识别时原样返回。"""
    column = resolve_feature_column(name)
    return FEATURE_LABELS.get(column, name) if column else name


class FeatureVector(Base):
    """与提交一对一的 14 维特征向量。"""

    __tablename__ = "feature_vector"
    __table_args__ = (UniqueConstraint("commit_id", name="uq_feature_vector_commit"),)

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    commit_id: Mapped[int] = mapped_column(
        BigIntFK, ForeignKey("commit.id", ondelete="CASCADE"), nullable=False
    )

    # 允许为空：外部导入/历史脏样本可能缺某维特征，清洗步骤据此识别「缺失特征」；
    # 正常分析管线始终写满 14 维。训练/预测遇到空值会跳过该样本，而不是当 0 使用。
    f1_ns: Mapped[int | None] = mapped_column(Integer, nullable=True, default=0)
    f2_nd: Mapped[int | None] = mapped_column(Integer, nullable=True, default=0)
    f3_nf: Mapped[int | None] = mapped_column(Integer, nullable=True, default=0)
    f4_entropy: Mapped[float | None] = mapped_column(Float, nullable=True, default=0.0)
    f5_la: Mapped[int | None] = mapped_column(Integer, nullable=True, default=0)
    f6_ld: Mapped[int | None] = mapped_column(Integer, nullable=True, default=0)
    f7_lt: Mapped[int | None] = mapped_column(Integer, nullable=True, default=0)
    f8_fix: Mapped[bool | None] = mapped_column(Boolean, nullable=True, default=False)
    f9_ndev: Mapped[int | None] = mapped_column(Integer, nullable=True, default=0)
    f10_age: Mapped[float | None] = mapped_column(Float, nullable=True, default=0.0)
    f11_sexp: Mapped[float | None] = mapped_column(Float, nullable=True, default=0.0)
    f12_rexp: Mapped[float | None] = mapped_column(Float, nullable=True, default=0.0)
    f13_exp: Mapped[float | None] = mapped_column(Float, nullable=True, default=0.0)
    f14_nuc: Mapped[int | None] = mapped_column(Integer, nullable=True, default=0)

    extracted_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )

    feature_set: Mapped[str] = mapped_column(
        String(20), nullable=False, default=FeatureSet.KAMEI14.value
    )
    semantic_vector: Mapped[list[float] | None] = mapped_column(JSON)

    # 数据清洗标记（A4）：不物理删除行，避免历史预测失去特征；
    # is_duplicate 表示与更早样本的 14 维特征完全相同，is_excluded 表示不参与训练 / 预测。
    is_duplicate: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="0"
    )
    is_excluded: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="0"
    )

    commit: Mapped[Commit] = relationship(back_populates="feature_vector")

    @classmethod
    def feature_names(cls) -> tuple[str, ...]:
        """返回 14 维特征的字段名，顺序固定。"""
        return FEATURE_NAMES

    def to_array(self) -> list[float]:
        """按固定顺序返回特征值数组，供模型输入使用。"""
        return [float(getattr(self, name)) for name in FEATURE_NAMES]

    def __repr__(self) -> str:
        return f"<FeatureVector commit_id={self.commit_id}>"
