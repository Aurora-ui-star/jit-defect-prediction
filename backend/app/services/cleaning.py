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

import re
from bisect import bisect_right

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode
from app.core.feature_sets import KAMEI14, SEMANTIC, atomic_feature_sets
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
_SEMANTIC_FEATURE = re.compile(r"^s(\d+)$")


def _light(feature_set: str) -> bool:
    """不需要语义向量时只查统计列，避免把 768 维 JSON 整列读出。"""
    return SEMANTIC not in atomic_feature_sets(feature_set)


def _feature_key(vector: FeatureVector, feature_set: str) -> tuple:
    atoms = atomic_feature_sets(feature_set)
    values: list = []
    if KAMEI14 in atoms:
        values.extend(getattr(vector, name) for name in FEATURE_NAMES)
    if SEMANTIC in atoms:
        vector_values = vector.semantic_vector or []
        values.extend(vector_values)
    return tuple(values)


def _has_missing(vector: FeatureVector, feature_set: str) -> bool:
    atoms = atomic_feature_sets(feature_set)
    if KAMEI14 in atoms and any(getattr(vector, name) is None for name in FEATURE_NAMES):
        return True
    return bool(SEMANTIC in atoms and not vector.semantic_vector)


def _view_rows(
    session: Session,
    repository: Repository,
    feature_set: str,
    *,
    include_excluded: bool = True,
    light: bool | None = None,
):
    atoms = atomic_feature_sets(feature_set)
    repo = FeatureVectorRepo(session)
    return repo.list_by_repository(
        repository.id,
        feature_set=feature_set,
        include_excluded=include_excluded,
        include_superset=feature_set == FeatureSet.KAMEI14.value,
        require_complete=False,
        light=(SEMANTIC not in atoms) if light is None else light,
    )


def _vector_value(vector: FeatureVector, feature: str) -> float | None:
    if feature in FEATURE_NAMES:
        value = getattr(vector, feature)
        return None if value is None else float(value)
    match = _SEMANTIC_FEATURE.match(feature)
    if match is None:
        return None
    values = vector.semantic_vector or []
    index = int(match.group(1))
    if index >= len(values):
        return None
    return float(values[index])


def _feature_value(vector: FeatureVector, feature: str, feature_set: str) -> float | None:
    atoms = atomic_feature_sets(feature_set)
    if feature in FEATURE_NAMES:
        if KAMEI14 not in atoms:
            raise ApiError(
                ErrorCode.FEATURE_UNKNOWN,
                f"特征 {feature} 不属于当前特征集 {feature_set}（14 维未启用）",
            )
        return _vector_value(vector, feature)
    match = _SEMANTIC_FEATURE.match(feature)
    if match is None:
        raise ApiError(ErrorCode.FEATURE_UNKNOWN, f"未知特征：{feature}")
    if SEMANTIC not in atoms:
        raise ApiError(
            ErrorCode.FEATURE_UNKNOWN,
            f"特征 {feature} 不属于当前特征集 {feature_set}（语义特征未启用）",
        )
    if int(match.group(1)) >= 768:
        raise ApiError(ErrorCode.FEATURE_UNKNOWN, f"未知特征：{feature}")
    return _vector_value(vector, feature)


def label_conflicts(
    session: Session, repository: Repository, *, feature_set: str = DEFAULT_FEATURE_SET
) -> dict[tuple, list[bool]]:
    """找出标注互相矛盾的样本组：特征组合 → 出现过的标签集合。

    判定口径是「标签噪声」：所选特征集下特征完全相同、标注却一正一负。同一组
    特征既被标成缺陷又被标成无缺陷，说明其中至少一条标注不可信，整组都不再参与训练。
    """
    rows = _view_rows(session, repository, feature_set, light=_light(feature_set))
    labels: dict[tuple, set[bool]] = {}
    for vector, commit in rows:
        if commit.is_defect_introducing is None:
            continue
        if _has_missing(vector, feature_set):
            continue
        labels.setdefault(_feature_key(vector, feature_set), set()).add(
            bool(commit.is_defect_introducing)
        )

    return {key: sorted(values) for key, values in labels.items() if len(values) > 1}


def latest_cleaning(
    session: Session, repository_id: int, *, feature_set: str | None = None
) -> CleaningRun | None:
    """返回该仓库最近一次清洗记录；指定 feature_set 时只看同一口径的记录。"""
    stmt = (
        select(CleaningRun)
        .where(CleaningRun.repository_id == repository_id)
        .order_by(CleaningRun.executed_at.desc(), CleaningRun.id.desc())
    )
    runs = session.scalars(stmt)
    for run in runs:
        if feature_set is None:
            return run
        recorded = (run.after or {}).get("feature_set")
        if recorded in (None, feature_set):
            return run
    return None


def compute_stats(
    session: Session, repository: Repository, *, feature_set: str = DEFAULT_FEATURE_SET
) -> dict:
    """样本统计：总数 / 已标注 / 缺陷 / 正例率 + 重复 / 缺失 / 冲突 / 最近清洗时间。"""
    rows = _view_rows(
        session, repository, feature_set, include_excluded=False, light=_light(feature_set)
    )
    groups: dict[tuple, int] = {}
    missing = 0
    labeled = defects = 0
    for vector, commit in rows:
        key = _feature_key(vector, feature_set)
        groups[key] = groups.get(key, 0) + 1
        if _has_missing(vector, feature_set):
            missing += 1
        if commit.is_defect_introducing is not None:
            labeled += 1
            defects += 1 if commit.is_defect_introducing else 0

    duplicates = sum(count - 1 for count in groups.values() if count > 1)
    conflicts = label_conflicts(session, repository, feature_set=feature_set)
    inconsistent = sum(count for key, count in groups.items() if key in conflicts)
    last = latest_cleaning(session, repository.id, feature_set=feature_set)
    return {
        "total": len(rows),
        "labeled": labeled,
        "defects": defects,
        "positive_rate": None if labeled == 0 else defects / labeled,
        "duplicates": duplicates,
        "missing": missing,
        "inconsistent": inconsistent,
        "feature_set": feature_set,
        "last_cleaning_at": last.executed_at.isoformat() if last else None,
    }


def run_cleaning(
    session: Session,
    repository: Repository,
    steps: list[str],
    *,
    feature_set: str = DEFAULT_FEATURE_SET,
) -> CleaningRun:
    """按所选步骤执行清洗并写入 cleaning_run；步骤非法返回 CLEANING_OPTION_INVALID。"""
    unknown = [step for step in steps if step not in CLEANING_STEPS]
    if not steps or unknown:
        allowed = "、".join(CLEANING_STEPS)
        raise ApiError(
            ErrorCode.CLEANING_OPTION_INVALID,
            f"清洗步骤只能是 {allowed}，收到 {steps!r}",
        )

    rows = _view_rows(
        session, repository, feature_set, include_excluded=True, light=_light(feature_set)
    )
    # 每次清洗都从原始数据重新评估，避免重复执行把排除标记越积越多
    for vector, _ in rows:
        vector.is_duplicate = False
        vector.is_excluded = False
    session.flush()

    before = compute_stats(session, repository, feature_set=feature_set)

    if "dedupe" in steps:
        ordered = sorted(rows, key=lambda item: (item[1].committed_at, item[1].id))
        seen: set[tuple] = set()
        for vector, _ in ordered:
            if _has_missing(vector, feature_set):
                continue
            key = _feature_key(vector, feature_set)
            if key in seen:
                vector.is_duplicate = True
                vector.is_excluded = True
            else:
                seen.add(key)

    if "drop_missing" in steps:
        for vector, _ in rows:
            if _has_missing(vector, feature_set):
                vector.is_excluded = True

    conflicts = label_conflicts(session, repository, feature_set=feature_set)
    if "resolve_inconsistent" in steps:
        for vector, _ in rows:
            if _has_missing(vector, feature_set):
                continue
            if _feature_key(vector, feature_set) in conflicts:
                vector.is_excluded = True

    session.flush()

    after = compute_stats(session, repository, feature_set=feature_set)
    run = CleaningRun(
        repository_id=repository.id,
        steps=list(steps),
        before={
            **{key: before[key] for key in ("total", "labeled", "defects", "inconsistent")},
            "feature_set": feature_set,
        },
        after={
            **{key: after[key] for key in ("total", "labeled", "defects", "inconsistent")},
            "feature_set": feature_set,
        },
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
    feature_set: str = DEFAULT_FEATURE_SET,
) -> dict:
    """某特征在清洗前 / 后的分布；两次调用复用同一组桶边界。"""
    atoms = atomic_feature_sets(feature_set)
    if feature in FEATURE_NAMES:
        if KAMEI14 not in atoms:
            raise ApiError(
                ErrorCode.FEATURE_UNKNOWN,
                f"特征 {feature} 不属于当前特征集 {feature_set}（14 维未启用）",
            )
    else:
        match = _SEMANTIC_FEATURE.match(feature)
        if match is None or SEMANTIC not in atoms or int(match.group(1)) >= 768:
            raise ApiError(
                ErrorCode.FEATURE_UNKNOWN,
                f"特征 {feature} 不属于当前特征集 {feature_set}",
            )

    loads_semantic = feature not in FEATURE_NAMES
    all_rows = _view_rows(
        session, repository, feature_set, include_excluded=True, light=not loads_semantic
    )
    before_values = [
        value
        for vector, _ in all_rows
        if (value := _feature_value(vector, feature, feature_set)) is not None
    ]
    edges = _bin_edges(before_values, bins)

    if stage == "after":
        last = latest_cleaning(session, repository.id, feature_set=feature_set)
        if last is None:
            return {
                "feature": feature,
                "stage": "after",
                "feature_set": feature_set,
                "available": False,
                "reason": "该仓库尚未执行清洗，没有清洗后的分布",
                "total": 0,
                "bins": [],
            }
        rows = _view_rows(
            session, repository, feature_set, include_excluded=False, light=not loads_semantic
        )
    else:
        rows = all_rows

    values = [
        value
        for vector, _ in rows
        if (value := _feature_value(vector, feature, feature_set)) is not None
    ]
    counts = [0] * (len(edges) - 1)
    for value in values:
        index = bisect_right(edges, value) - 1
        index = min(max(index, 0), len(counts) - 1)
        counts[index] += 1

    return {
        "feature": feature,
        "stage": stage,
        "feature_set": feature_set,
        "available": True,
        "reason": None,
        "total": len(values),
        "bins": [
            {"from": edges[index], "to": edges[index + 1], "count": counts[index]}
            for index in range(len(counts))
        ],
    }
