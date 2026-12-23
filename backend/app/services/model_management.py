"""模型 / 数据集 / 仓库的生效切换、删除与产物清理（B8 / B9）。

删除是破坏性操作，口径：

- 模型：生效模型不允许直接删（先切换到别的模型），删除记录时同步删除 `{id}.pkl`；
- 数据集：只删登记记录，不动原始 CSV（原始文件本就不入库）；
- 仓库：连带删除提交、特征、预测、该仓库训练的模型与产物；
- 产物清理：删除孤儿 `.pkl`（文件存在但 model_run 记录已不存在）。
"""

from __future__ import annotations

import contextlib
import os
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import delete as sql_delete
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode
from app.models.cleaning_run import CleaningRun
from app.models.commit import Commit
from app.models.dataset import Dataset
from app.models.dataset_sample import DatasetSample
from app.models.feature_vector import FeatureVector
from app.models.model_run import ModelRun
from app.models.prediction import Prediction
from app.models.repository import Repository
from app.services.model_scope import SCOPE_DATASET, dataset_key_of, scope_of

ARTIFACT_SUFFIX = ".pkl"


def models_dir() -> Path:
    """模型产物目录；可用 `JIT_MODELS_DIR` 覆盖，默认仓库根 `data/models`。"""
    configured = os.environ.get("JIT_MODELS_DIR")
    if configured:
        return Path(configured)
    return Path(__file__).resolve().parents[3] / "data" / "models"


def _remove_artifact(model_id: int) -> None:
    path = models_dir() / f"{model_id}{ARTIFACT_SUFFIX}"
    path.unlink(missing_ok=True)


def _pick_successor(session: Session, removed: ModelRun) -> ModelRun | None:
    """挑出删掉生效模型后该接替它的模型。

    只在同一作用域内挑，且只从同算法同特征集里选：跨算法替换会悄悄改变
    预测口径（比如删掉逻辑回归后跳去用 Transformer），用户难以察觉。
    同组里没有别的模型时返回 None，表示这个作用域暂时没有生效模型。
    """
    # 已删除的模型不参与接替；作用域必须一致（数据集模型与全局模型同为
    # repository_id=NULL，但用途不同，不能互相接替）
    stmt = select(ModelRun).where(ModelRun.id != removed.id, ModelRun.deleted_at.is_(None))
    scope = scope_of(removed)
    dataset_key = dataset_key_of(removed)
    if removed.repository_id is None:
        stmt = stmt.where(ModelRun.repository_id.is_(None))
    else:
        stmt = stmt.where(ModelRun.repository_id == removed.repository_id)

    group = [
        model
        for model in session.scalars(stmt)
        if scope_of(model) == scope
        and (scope != SCOPE_DATASET or dataset_key_of(model) == dataset_key)
        and (removed.repository_id is not None or model.owner_id == removed.owner_id)
        and model.model_type == removed.model_type
        and model.feature_set == removed.feature_set
    ]
    if not group:
        return None
    # AUC 为空的一律排最后：没有指标就无法比较，不该由它接替
    return max(group, key=lambda model: (model.auc is not None, model.auc or 0.0, model.id))


def delete_model(session: Session, model_id: int) -> None:
    """删除模型记录与产物。

    生效模型不再拒绝删除：手动切换入口已经去掉，若仍拒绝，用户会永远删不掉
    当前生效的那个模型。这里改成先从同组挑一个接替，再执行删除。
    """
    model = session.get(ModelRun, model_id)
    if model is None:
        raise ApiError(ErrorCode.MODEL_RUN_NOT_FOUND)

    if model.deleted_at is not None:
        raise ApiError(ErrorCode.MODEL_RUN_NOT_FOUND)

    if model.is_active:
        successor = _pick_successor(session, model)
        if successor is not None:
            successor.is_active = True

    # 标记删除：行保留，列表与模型选择立即看不到；预测行一并清掉，避免孤儿
    model.is_active = False
    model.deleted_at = datetime.now(UTC).replace(tzinfo=None)
    session.execute(sql_delete(Prediction).where(Prediction.model_run_id == model_id))
    session.commit()
    # 产物删除放到提交之后，失败也只是留下孤儿文件
    with contextlib.suppress(OSError):
        _remove_artifact(model_id)


def delete_dataset(session: Session, dataset_id: int) -> None:
    """删除数据集登记及其上传样本；不存在返回 DATASET_NOT_FOUND。"""
    dataset = session.get(Dataset, dataset_id)
    if dataset is None:
        raise ApiError(ErrorCode.DATASET_NOT_FOUND)
    # SQLite 默认不启用外键级联，显式删除避免留下孤儿样本
    session.execute(sql_delete(DatasetSample).where(DatasetSample.dataset_id == dataset_id))
    session.delete(dataset)
    session.commit()


def delete_repository(session: Session, repository_id: int) -> list[int]:
    """删除仓库及其提交 / 特征 / 预测 / 模型，返回被删除的模型 id（供删产物）。"""
    repository = session.get(Repository, repository_id)
    if repository is None:
        raise ApiError(ErrorCode.REPOSITORY_NOT_FOUND)

    model_ids = list(
        session.scalars(select(ModelRun.id).where(ModelRun.repository_id == repository_id))
    )
    commit_ids = select(Commit.id).where(Commit.repository_id == repository_id)
    session.execute(sql_delete(Prediction).where(Prediction.commit_id.in_(commit_ids)))
    session.execute(sql_delete(FeatureVector).where(FeatureVector.commit_id.in_(commit_ids)))
    session.execute(sql_delete(Commit).where(Commit.repository_id == repository_id))
    session.execute(sql_delete(ModelRun).where(ModelRun.repository_id == repository_id))
    # 清洗记录同样依赖外键级联；SQLite 下需显式删除
    session.execute(sql_delete(CleaningRun).where(CleaningRun.repository_id == repository_id))
    session.delete(repository)
    session.commit()

    for model_id in model_ids:
        _remove_artifact(model_id)
    return model_ids


def cleanup_orphan_artifacts(session: Session) -> int:
    """删除没有对应 model_run 记录的 `.pkl`，返回删除数量。

    库中一条模型记录都没有时直接返回 0：这通常意味着刚初始化、连错库或
    清库后重启，此时所有文件都会被判成「孤儿」，删除没有任何意义。
    """
    directory = models_dir()
    if not directory.is_dir():
        return 0

    known = set(session.scalars(select(ModelRun.id)))
    if not known:
        return 0

    removed = 0
    for path in directory.glob(f"*{ARTIFACT_SUFFIX}"):
        try:
            model_id = int(path.stem)
        except ValueError:
            continue
        if model_id not in known:
            path.unlink(missing_ok=True)
            removed += 1
    return removed
