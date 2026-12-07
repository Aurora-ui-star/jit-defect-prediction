"""生成一个「脏数据」演示仓库，用于验收数据清洗的三个步骤。

真实仓库不会出现这些脏数据：提交哈希唯一、特征由程序计算、标签由 SZZ 生成。
本脚本按固定规则造一个可复现的仓库：

- 20 对 14 维特征完全相同的提交（重复样本）
- 6 对特征相同、标签相反的提交（标注冲突）
- 10 条缺少一维特征的提交（缺失特征）

用法（在 backend/ 下，激活 venv）：

    python scripts/seed_dirty_cleaning_demo.py

脚本可重复执行：已存在同 URL 的仓库会先清空再重建。
"""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models.cleaning_run import CleaningRun
from app.models.commit import Commit
from app.models.feature_vector import FeatureSet, FeatureVector
from app.models.model_run import ModelRun
from app.models.prediction import Prediction
from app.models.repository import Repository, TaskStatus
from app.services.cleaning import compute_stats

URL = "https://github.com/demo/dirty-cleaning-demo"
TOTAL = 100


def _features(index: int) -> dict[str, float | int | bool]:
    """确定性的 14 维特征；同一 base 索引得到完全相同的特征。"""
    return {
        "f1_ns": index % 7,
        "f2_nd": index % 5,
        "f3_nf": index % 6,
        "f4_entropy": (index % 11) / 10,
        "f5_la": index % 13,
        "f6_ld": index % 9,
        "f7_lt": index * 3,
        "f8_fix": index % 2 == 0,
        "f9_ndev": index % 6,
        "f10_age": float(index % 40),
        "f11_sexp": (index % 9) / 20,
        "f12_rexp": (index % 5) / 20,
        "f13_exp": (index % 7) / 10,
        "f14_nuc": index % 8,
    }


def _reset_repository(session: Session) -> None:
    repo = session.scalar(select(Repository).where(Repository.url == URL))
    if repo is None:
        return
    commit_ids = list(session.scalars(select(Commit.id).where(Commit.repository_id == repo.id)))
    if commit_ids:
        session.execute(delete(Prediction).where(Prediction.commit_id.in_(commit_ids)))
        session.execute(delete(FeatureVector).where(FeatureVector.commit_id.in_(commit_ids)))
        session.execute(delete(Commit).where(Commit.repository_id == repo.id))
    session.execute(delete(ModelRun).where(ModelRun.repository_id == repo.id))
    session.execute(delete(CleaningRun).where(CleaningRun.repository_id == repo.id))
    session.delete(repo)
    session.commit()


def seed() -> None:
    with SessionLocal() as session:
        _reset_repository(session)

        repository = Repository(
            url=URL,
            status=TaskStatus.DONE.value,
            max_commits=TOTAL,
            default_branch="main",
        )
        session.add(repository)
        session.flush()

        base_time = datetime(2025, 1, 1)
        rows: list[tuple[int, dict[str, float | int | bool], bool | None]] = []

        # 0..39：20 对重复样本（特征相同、标签相同）
        for pair in range(20):
            base = pair * 2
            features = _features(base)
            label = base % 4 == 0
            for offset in range(2):
                rows.append((base + offset, features, label))

        # 40..51：6 对标注冲突（特征相同、标签相反）
        for pair in range(6):
            base = 40 + pair * 2
            features = _features(200 + base)
            rows.append((base, features, True))
            rows.append((base + 1, features, False))

        # 52..61：10 条缺失特征（熵为空）
        for index in range(52, 62):
            features = _features(400 + index)
            features["f4_entropy"] = None
            rows.append((index, features, index % 2 == 0))

        # 62..99：正常样本
        for index in range(62, TOTAL):
            rows.append((index, _features(600 + index), index % 2 == 0))

        for order, (_, features, label) in enumerate(rows):
            commit = Commit(
                repository_id=repository.id,
                commit_hash=f"{20000 + order:040x}",
                author=f"dev{order % 7}",
                committed_at=base_time + timedelta(hours=order),
                is_defect_introducing=label,
            )
            session.add(commit)
            session.flush()
            vector = FeatureVector(
                commit_id=commit.id,
                feature_set=FeatureSet.KAMEI14.value,
                **features,
            )
            session.add(vector)
            session.flush()
            # 列默认值会在 INSERT 时把 None 变成 0；先插入再显式置空，才真的是「缺失」
            for name, value in features.items():
                if value is None:
                    setattr(vector, name, None)
            session.flush()
        session.commit()

        stats = compute_stats(session, repository)
        print(f"仓库 id={repository.id} url={URL}")
        print(
            "预期：total=100 duplicates=26 inconsistent=12 missing=10；"
            f"实际：total={stats['total']} duplicates={stats['duplicates']} "
            f"inconsistent={stats['inconsistent']} missing={stats['missing']}"
        )


if __name__ == "__main__":
    seed()
