"""A4 数据清洗与特征分布。

口径（见 `add-dataset-console/design.md` 接口契约）：

- 清洗采用**标记而非删除**：`is_duplicate` 标记重复、`is_excluded` 表示不参与训练 / 预测；
- `dedupe`：14 维特征完全相同的样本，保留最早的一条，其余标记为重复并排除；
- `drop_missing`：任一维特征缺失（NULL）的样本排除；
- `resolve_inconsistent`：同一提交被 SZZ 与上传数据集给出相反标注时，把该提交的样本排除；
- `normalize`：按当前未排除样本拟合 min-max 区间，记录归一化前后的均值与标准差
  （诊断口径，只用于展示；训练时的区间由训练集单独拟合，见
  `app.offline.normalization`）；
- 每次清洗写一条 `cleaning_run`，保存所选步骤、前后计数与归一化统计；
- 特征分布：`before` 用等频分位点生成桶边界，`after` 复用同一组边界。
"""

from __future__ import annotations

from bisect import bisect_right

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode
from app.models.cleaning_run import CleaningRun
from app.models.commit import Commit
from app.models.dataset_sample import DatasetSample
from app.models.feature_vector import FEATURE_NAMES, FeatureSet, FeatureVector
from app.models.repository import Repository
from app.offline.normalization import describe, fit_bounds
from app.repositories import FeatureVectorRepo

CLEANING_STEPS: tuple[str, ...] = (
    "dedupe",
    "drop_missing",
    "resolve_inconsistent",
    "normalize",
)
DEFAULT_FEATURE_SET = FeatureSet.KAMEI14.value


def _feature_key(vector: FeatureVector) -> tuple:
    return tuple(getattr(vector, name) for name in FEATURE_NAMES)


def _has_missing(vector: FeatureVector) -> bool:
    return any(getattr(vector, name) is None for name in FEATURE_NAMES)


def label_conflicts(session: Session, repository: Repository) -> dict[str, list[bool]]:
    """找出同一提交被给出相反标注的情况：提交哈希 → 出现过的标签集合。

    冲突来源有两处：SZZ 给出的 `commit.is_defect_introducing`，以及上传数据集里的
    `dataset_sample.is_defect_introducing`。同一哈希出现两种取值即视为冲突。
    """
    labels: dict[str, set[bool]] = {}
    commits = session.scalars(select(Commit).where(Commit.repository_id == repository.id))
    for commit in commits:
        if commit.is_defect_introducing is not None:
            labels.setdefault(commit.commit_hash, set()).add(bool(commit.is_defect_introducing))

    if not labels:
        return {}

    samples = session.scalars(
        select(DatasetSample).where(DatasetSample.commit_hash.in_(tuple(labels)))
    )
    for sample in samples:
        if sample.is_defect_introducing is not None:
            labels[sample.commit_hash].add(bool(sample.is_defect_introducing))

    return {
        commit_hash: sorted(values) for commit_hash, values in labels.items() if len(values) > 1
    }


def latest_cleaning(session: Session, repository_id: int) -> CleaningRun | None:
    """返回该仓库最近一次清洗记录。"""
    stmt = (
        select(CleaningRun)
        .where(CleaningRun.repository_id == repository_id)
        .order_by(CleaningRun.executed_at.desc(), CleaningRun.id.desc())
        .limit(1)
    )
    return session.scalar(stmt)


def compute_stats(
    session: Session, repository: Repository, *, feature_set: str = DEFAULT_FEATURE_SET
) -> dict:
    """样本统计：总数 / 已标注 / 缺陷 / 正例率 + 重复 / 缺失 / 冲突 / 最近清洗时间。"""
    rows = FeatureVectorRepo(session).list_by_repository(
        repository.id, feature_set=feature_set, include_superset=True
    )
    groups: dict[tuple, int] = {}
    missing = 0
    labeled = defects = 0
    for vector, commit in rows:
        key = _feature_key(vector)
        groups[key] = groups.get(key, 0) + 1
        if _has_missing(vector):
            missing += 1
        if commit.is_defect_introducing is not None:
            labeled += 1
            defects += 1 if commit.is_defect_introducing else 0

    duplicates = sum(count - 1 for count in groups.values() if count > 1)
    conflicts = label_conflicts(session, repository)
    last = latest_cleaning(session, repository.id)
    return {
        "total": len(rows),
        "labeled": labeled,
        "defects": defects,
        "positive_rate": None if labeled == 0 else defects / labeled,
        "duplicates": duplicates,
        "missing": missing,
        "inconsistent": len(conflicts),
        "last_cleaning_at": last.executed_at.isoformat() if last else None,
    }


def run_cleaning(session: Session, repository: Repository, steps: list[str]) -> CleaningRun:
    """按所选步骤执行清洗并写入 cleaning_run；步骤非法返回 CLEANING_OPTION_INVALID。"""
    unknown = [step for step in steps if step not in CLEANING_STEPS]
    if not steps or unknown:
        allowed = "、".join(CLEANING_STEPS)
        raise ApiError(
            ErrorCode.CLEANING_OPTION_INVALID,
            f"清洗步骤只能是 {allowed}，收到 {steps!r}",
        )

    repo = FeatureVectorRepo(session)
    rows = repo.list_by_repository(
        repository.id, feature_set=DEFAULT_FEATURE_SET, include_excluded=True, include_superset=True
    )
    # 每次清洗都从原始数据重新评估，避免重复执行把排除标记越积越多
    for vector, _ in rows:
        vector.is_duplicate = False
        vector.is_excluded = False
    session.flush()

    before = compute_stats(session, repository, feature_set=DEFAULT_FEATURE_SET)

    if "dedupe" in steps:
        ordered = sorted(rows, key=lambda item: (item[1].committed_at, item[1].id))
        seen: set[tuple] = set()
        for vector, _ in ordered:
            key = _feature_key(vector)
            if key in seen:
                vector.is_duplicate = True
                vector.is_excluded = True
            else:
                seen.add(key)

    if "drop_missing" in steps:
        for vector, _ in rows:
            if _has_missing(vector):
                vector.is_excluded = True

    conflicts = label_conflicts(session, repository)
    if "resolve_inconsistent" in steps:
        for vector, commit in rows:
            if commit.commit_hash in conflicts:
                vector.is_excluded = True

    session.flush()

    normalization: dict | None = None
    if "normalize" in steps:
        # 诊断口径：按「当前未排除且特征完整」的样本拟合，仅用于展示这一步做了什么；
        # 训练时的区间必须只由训练集拟合，见 app.offline.normalization。
        included = [
            vector for vector, _ in rows if not vector.is_excluded and not _has_missing(vector)
        ]
        names = list(FEATURE_NAMES)
        matrix = [[float(getattr(vector, name)) for name in FEATURE_NAMES] for vector in included]
        bounds = fit_bounds(names, matrix)
        normalization = {
            "method": "min-max",
            "scope": "all_included",
            "samples": len(matrix),
            "features": describe(names, matrix, bounds),
        }
        session.flush()

    after = compute_stats(session, repository, feature_set=DEFAULT_FEATURE_SET)
    run = CleaningRun(
        repository_id=repository.id,
        steps=list(steps),
        before={key: before[key] for key in ("total", "labeled", "defects", "inconsistent")},
        after={key: after[key] for key in ("total", "labeled", "defects", "inconsistent")},
        normalization=normalization,
    )
    session.add(run)
    session.commit()
    session.refresh(run)
    return run


def _bin_edges(values: list[float], bins: int) -> list[float]:
    """按等频分位点生成桶边界，保证严格递增。"""
    ordered = sorted(values)
    if not ordered:
        return [0.0, 1.0]

    cuts = [
        ordered[min(int(round(index * len(ordered) / bins)), len(ordered) - 1)]
        for index in range(bins + 1)
    ]
    edges = [cuts[0]]
    for cut in cuts[1:-1]:
        if cut > edges[-1]:
            edges.append(cut)
    top = ordered[-1]
    if top <= edges[-1]:
        top = edges[-1] + 1e-9
    edges.append(top)
    return edges if len(edges) >= 2 else [ordered[0], ordered[0] + 1e-9]


def feature_distribution(
    session: Session,
    repository: Repository,
    *,
    feature: str,
    stage: str,
    bins: int,
) -> dict:
    """某特征在清洗前 / 后的分布；两次调用复用同一组桶边界。"""
    if feature not in FEATURE_NAMES:
        raise ApiError(ErrorCode.FEATURE_UNKNOWN, f"未知特征：{feature}")

    repo = FeatureVectorRepo(session)
    all_rows = repo.list_by_repository(
        repository.id, feature_set=DEFAULT_FEATURE_SET, include_excluded=True, include_superset=True
    )
    before_values = [
        float(getattr(vector, feature))
        for vector, _ in all_rows
        if getattr(vector, feature) is not None
    ]
    edges = _bin_edges(before_values, bins)

    if stage == "after":
        last = latest_cleaning(session, repository.id)
        if last is None:
            return {
                "feature": feature,
                "stage": "after",
                "available": False,
                "reason": "该仓库尚未执行清洗，没有清洗后的分布",
                "total": 0,
                "bins": [],
            }
        rows = repo.list_by_repository(
            repository.id, feature_set=DEFAULT_FEATURE_SET, include_superset=True
        )
    else:
        rows = all_rows

    values = [
        float(getattr(vector, feature))
        for vector, _ in rows
        if getattr(vector, feature) is not None
    ]
    counts = [0] * (len(edges) - 1)
    for value in values:
        index = bisect_right(edges, value) - 1
        index = min(max(index, 0), len(counts) - 1)
        counts[index] += 1

    return {
        "feature": feature,
        "stage": stage,
        "available": True,
        "reason": None,
        "total": len(values),
        "bins": [
            {"from": edges[index], "to": edges[index + 1], "count": counts[index]}
            for index in range(len(counts))
        ],
    }
