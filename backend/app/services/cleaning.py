"""A4 数据清洗与特征分布。

口径（见 `add-dataset-console/design.md` 接口契约）：

- 清洗采用**标记而非删除**：`is_duplicate` 标记重复、`is_excluded` 表示不参与训练 / 预测；
- `dedupe`：14 维特征完全相同的样本，保留最早的一条，其余标记为重复并排除；
- `drop_missing`：任一维特征缺失（NULL）的样本排除；
- `resolve_inconsistent`：14 维特征完全相同、标注却相反（标签噪声）的样本，全部排除；
- 每次清洗写一条 `cleaning_run`，保存所选步骤与前后计数；
- 特征分布：`before` 用等频分位点生成桶边界，`after` 复用同一组边界。
"""

from __future__ import annotations

from bisect import bisect_right

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode
from app.models.cleaning_run import CleaningRun
from app.models.feature_vector import FEATURE_NAMES, FeatureSet, FeatureVector
from app.models.repository import Repository
from app.repositories import FeatureVectorRepo

CLEANING_STEPS: tuple[str, ...] = (
    "dedupe",
    "drop_missing",
    "resolve_inconsistent",
)
DEFAULT_FEATURE_SET = FeatureSet.KAMEI14.value


def _feature_key(vector: FeatureVector) -> tuple:
    return tuple(getattr(vector, name) for name in FEATURE_NAMES)


def _has_missing(vector: FeatureVector) -> bool:
    return any(getattr(vector, name) is None for name in FEATURE_NAMES)


def label_conflicts(session: Session, repository: Repository) -> dict[tuple, list[bool]]:
    """找出标注互相矛盾的样本组：特征组合 → 出现过的标签集合。

    判定口径是「标签噪声」：14 维特征完全相同、标注却一正一负。同一组特征
    既被标成缺陷又被标成无缺陷，说明其中至少一条标注不可信，整组都不再参与训练。
    """
    rows = FeatureVectorRepo(session).list_by_repository(
        repository.id, feature_set=DEFAULT_FEATURE_SET, include_excluded=True, include_superset=True
    )
    labels: dict[tuple, set[bool]] = {}
    for vector, commit in rows:
        if commit.is_defect_introducing is None:
            continue
        # 全空向量没有任何可比较的特征，不参与「特征相同」的判定
        if all(getattr(vector, name) is None for name in FEATURE_NAMES):
            continue
        labels.setdefault(_feature_key(vector), set()).add(bool(commit.is_defect_introducing))

    return {key: sorted(values) for key, values in labels.items() if len(values) > 1}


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
    inconsistent = sum(count for key, count in groups.items() if key in conflicts)
    last = latest_cleaning(session, repository.id)
    return {
        "total": len(rows),
        "labeled": labeled,
        "defects": defects,
        "positive_rate": None if labeled == 0 else defects / labeled,
        "duplicates": duplicates,
        "missing": missing,
        "inconsistent": inconsistent,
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
        for vector, _ in rows:
            if _feature_key(vector) in conflicts:
                vector.is_excluded = True

    session.flush()

    after = compute_stats(session, repository, feature_set=DEFAULT_FEATURE_SET)
    run = CleaningRun(
        repository_id=repository.id,
        steps=list(steps),
        before={key: before[key] for key in ("total", "labeled", "defects", "inconsistent")},
        after={key: after[key] for key in ("total", "labeled", "defects", "inconsistent")},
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
