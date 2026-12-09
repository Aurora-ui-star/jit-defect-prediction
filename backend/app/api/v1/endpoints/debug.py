"""临时调试接口（仅供测试，答辩后整体删除）。

对应变更 `add-debug-console`（skip_specs，不进正式规格）。这个接口只解决两件事：

1. **证明深层语义特征确实进了模型**：用同一时间切分做「14 维 vs 14 维 + 768 维」
   的逻辑回归消融对比，而不是只看特征表里有没有向量；
2. **列出每个模型的全部训练指标**，便于逐个核对。

删除步骤见 `openspec/changes/add-debug-console/tasks.md` 第 3 节。
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import PrincipalDep
from app.core.errors import ApiError, ErrorCode, success
from app.db.session import get_db
from app.models.commit import Commit
from app.models.feature_vector import FeatureVector
from app.models.model_run import ModelRun
from app.models.prediction import Prediction
from app.offline.features import ALL_FEATURES, FEATURE_TO_COLUMN
from app.offline.metrics import effort_unaware_metrics
from app.offline.samples import Sample
from app.offline.training import training_data_from_samples
from app.services.prediction import model_for_repository
from app.tenancy import owned_repository

router = APIRouter(tags=["debug"])

DbSession = Annotated[Session, Depends(get_db)]

#: 与训练管线一致的时间切分比例
TRAIN_RATIO = 0.8


def _samples(db: Session, repository_id: int) -> list[Sample]:
    """把已算特征的提交还原成带标签样本（含语义向量各维）。"""
    rows = db.execute(
        select(Commit, FeatureVector)
        .join(FeatureVector, FeatureVector.commit_id == Commit.id)
        .where(Commit.repository_id == repository_id)
        .order_by(Commit.committed_at)
    ).all()
    samples: list[Sample] = []
    for commit, vector in rows:
        if commit.is_defect_introducing is None:
            continue
        features = {
            name: float(getattr(vector, column)) for name, column in FEATURE_TO_COLUMN.items()
        }
        if vector.semantic_vector:
            features.update(
                {f"s{index}": float(value) for index, value in enumerate(vector.semantic_vector)}
            )
        samples.append(
            Sample(
                commit_hash=commit.commit_hash,
                committed_at=commit.committed_at,
                features=features,
                label=commit.is_defect_introducing,
            )
        )
    return samples


def _ablation(samples: list[Sample], semantic_dim: int) -> dict:
    """同一时间切分下对比两种特征集；返回各项指标，语义没有贡献时也能看出来。"""
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    semantic_names = [f"s{i}" for i in range(semantic_dim)]
    # 两类特征集必须使用**同一批提交**，否则指标差异里混入了样本差异。
    # 部分历史提交没有语义向量时，只在这部分提交缺失语义的仓库里会直接报
    # 「缺少特征」；对比实验应退回到同时具备两类特征的公共样本。
    comparable = (
        [sample for sample in samples if all(name in sample.features for name in semantic_names)]
        if semantic_dim
        else samples
    )
    if not comparable:
        return {"available": False, "reason": "没有同时具备专家特征与语义特征的样本"}

    cut = int(len(comparable) * TRAIN_RATIO)
    train, test = comparable[:cut], comparable[cut:]
    if (
        not train
        or not test
        or len({sample.label for sample in train}) < 2
        or len({sample.label for sample in test}) < 2
    ):
        return {"available": False, "reason": "样本不足或训练/测试集只有单一类别"}

    feature_sets = [
        ("kamei14", list(ALL_FEATURES)),
        ("kamei14+semantic", [*ALL_FEATURES, *semantic_names]),
    ]
    results: list[dict] = []
    for label, names in feature_sets:
        if label.endswith("semantic") and not semantic_dim:
            results.append(
                {"feature_set": label, "available": False, "reason": "本仓库没有语义向量"}
            )
            continue
        names = [name for name in names if name in train[0].features]
        data_train = training_data_from_samples(train, feature_names=names)
        data_test = training_data_from_samples(test, feature_names=names)
        scaler = StandardScaler().fit(data_train.features)
        model = LogisticRegression(max_iter=2000, class_weight="balanced")
        model.fit(scaler.transform(data_train.features), data_train.labels)
        scores = [
            float(row[1]) for row in model.predict_proba(scaler.transform(data_test.features))
        ]
        metrics = effort_unaware_metrics(data_test.labels, scores)
        results.append(
            {
                "feature_set": label,
                "available": True,
                "features": len(names),
                "auc": round(metrics.auc, 4),
                "f1": round(metrics.f1, 4),
                "precision": round(metrics.precision, 4),
            }
        )
    return {"available": True, "train": len(train), "test": len(test), "results": results}


@router.get("/debug/overview", summary="调试概览（临时接口，测试后删除）")
def debug_overview(
    db: DbSession,
    principal: PrincipalDep,
    repository_id: Annotated[int, Query(ge=1, description="仓库标识")],
) -> dict:
    """返回特征、标签、模型指标、预测分布与语义消融对比。"""
    repository = owned_repository(db, principal, repository_id)
    if repository is None:
        raise ApiError(ErrorCode.REPOSITORY_NOT_FOUND, f"仓库 {repository_id} 不存在")

    commit_total = db.scalar(select(func.count()).where(Commit.repository_id == repository_id)) or 0
    labeled = (
        db.scalar(
            select(func.count()).where(
                Commit.repository_id == repository_id,
                Commit.is_defect_introducing.is_not(None),
            )
        )
        or 0
    )
    defects = (
        db.scalar(
            select(func.count()).where(
                Commit.repository_id == repository_id,
                Commit.is_defect_introducing.is_(True),
            )
        )
        or 0
    )

    feature_rows = db.execute(
        select(
            FeatureVector.feature_set,
            func.count(),
            func.count(FeatureVector.semantic_vector),
        )
        .join(Commit, Commit.id == FeatureVector.commit_id)
        .where(Commit.repository_id == repository_id)
        .group_by(FeatureVector.feature_set)
    ).all()

    samples = _samples(db, repository_id)
    semantic_dim = 0
    with_semantic = 0
    for sample in samples:
        dim = sum(1 for key in sample.features if key.startswith("s") and key[1:].isdigit())
        if dim:
            with_semantic += 1
            semantic_dim = max(semantic_dim, dim)

    prediction_counts = dict(
        db.execute(
            select(Prediction.risk_level, func.count())
            .join(Commit, Commit.id == Prediction.commit_id)
            .where(Commit.repository_id == repository_id)
            .group_by(Prediction.risk_level)
        ).all()
    )

    # 风险列表与统计实际使用的模型（可能回退到全局模型）
    current_model = model_for_repository(db, repository_id)

    # 每次训练都会追加多条记录；按模型类型只保留最新一条，避免重复展示。
    # 仓库归属必须以 repository_id 为准，不能用模型名反推：模型名格式可能变化，
    # 且「仓库 1」与「仓库 10」这类编号会互相误匹配。
    latest_by_type: dict[str, ModelRun] = {}
    for run in db.scalars(
        select(ModelRun)
        .where(
            or_(
                ModelRun.repository_id == repository_id,
                ModelRun.repository_id.is_(None),
            )
        )
        .order_by(ModelRun.id)
    ):
        previous = latest_by_type.get(run.model_type)
        # 同类型既有仓库模型又有全局模型时优先展示仓库模型，全局模型仅作补充。
        if previous is None or run.repository_id == repository_id:
            latest_by_type[run.model_type] = run
    models = [latest_by_type[key] for key in sorted(latest_by_type)]

    payload = {
        "repository": {
            "id": repository.id,
            "url": repository.url,
            "status": repository.status,
            "stage": repository.stage,
            "max_commits": repository.max_commits,
            "last_analyzed_at": repository.last_analyzed_at.isoformat()
            if repository.last_analyzed_at
            else None,
        },
        "commits": {"total": commit_total, "labeled": labeled, "defects": defects},
        "features": {
            "sample_rows": len(samples),
            "with_semantic": with_semantic,
            "semantic_dim": semantic_dim,
            "by_set": [
                {"feature_set": feature_set, "rows": rows, "with_semantic": with_sem}
                for feature_set, rows, with_sem in feature_rows
            ],
        },
        "models": [
            {
                "id": run.id,
                "name": run.name,
                "model_type": run.model_type,
                "feature_set": run.feature_set,
                "scope": "repo"
                if run.repository_id == repository_id
                else "global"
                if run.repository_id is None
                else "cross",
                "is_active": run.is_active,
                "is_current": current_model is not None and run.id == current_model.id,
                "auc": run.auc,
                "f1": run.f1,
                "precision": run.precision,
                "mcc": run.mcc,
                "popt": run.popt,
                "recall_at_20pct_loc": run.recall_at_20pct_loc,
            }
            for run in models
        ],
        "predictions": {
            "total": sum(prediction_counts.values()),
            "by_level": {str(level): count for level, count in prediction_counts.items()},
        },
        "ablation": _ablation(samples, semantic_dim),
    }
    return success(payload)
