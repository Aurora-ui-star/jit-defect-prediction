"""模型 / 数据集 / 仓库的生效切换、删除与产物清理（B8 / B9）。

删除是破坏性操作，口径：

- 模型：删除记录时同步删除 `{id}.pkl`；删除生效模型时自动由同作用域 AUC 次优模型接替；
- 数据集：只删登记记录，不动原始 CSV（原始文件本就不入库）；
- 仓库：连带删除提交、特征、预测、该仓库训练的模型与产物；
- 产物清理：删除孤儿 `.pkl`（文件存在但 model_run 记录已不存在）。
"""

from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy import delete as sql_delete
from sqlalchemy import select
from sqlalchemy import update as sql_update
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
from app.services.model_scope import dataset_key_of, scope_of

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


def activate_model(session: Session, model_id: int) -> ModelRun:
    """把指定模型置为生效，同一作用域内的其他模型置为非生效。

    「作用域」指仓库模型各自一组、全局模型一组：切换仓库 A 的模型不应让仓库 B
    或全局模型失效（否则跨仓库列表会突然找不到可用模型）。
    """
    model = session.get(ModelRun, model_id)
    if model is None:
        raise ApiError(ErrorCode.MODEL_RUN_NOT_FOUND)

    if model.repository_id is not None:
        session.execute(
            sql_update(ModelRun)
            .where(ModelRun.repository_id == model.repository_id)
            .values(is_active=False)
        )
    else:
        # repository_id 为空有两种作用域：global 与 dataset。
        # 只有同一作用域（数据集模型还要同一 dataset_key）才互相取消生效。
        from app.services.model_scope import dataset_key_of, scope_of

        target_scope = scope_of(model)
        target_key = dataset_key_of(model)
        siblings = session.scalars(select(ModelRun).where(ModelRun.repository_id.is_(None))).all()
        for sibling in siblings:
            if scope_of(sibling) == target_scope and dataset_key_of(sibling) == target_key:
                sibling.is_active = False
    model.is_active = True
    session.commit()
    session.refresh(model)
    return model


def delete_model(session: Session, model_id: int) -> None:
    """删除模型记录与产物；若删的是生效模型，自动由同作用域 AUC 次优模型接替。"""
    model = session.get(ModelRun, model_id)
    if model is None:
        raise ApiError(ErrorCode.MODEL_RUN_NOT_FOUND)

    was_active = model.is_active
    repository_id = model.repository_id
    target_scope = scope_of(model)
    target_key = dataset_key_of(model)

    session.execute(sql_delete(Prediction).where(Prediction.model_run_id == model_id))
    session.delete(model)
    session.flush()

    if was_active:
        if repository_id is not None:
            candidates = list(
                session.scalars(
                    select(ModelRun).where(
                        ModelRun.repository_id == repository_id,
                        ModelRun.id != model_id,
                    )
                )
            )
        else:
            candidates = [
                candidate
                for candidate in session.scalars(
                    select(ModelRun).where(
                        ModelRun.repository_id.is_(None),
                        ModelRun.id != model_id,
                    )
                )
                if scope_of(candidate) == target_scope and dataset_key_of(candidate) == target_key
            ]
        replacement = max(
            (candidate for candidate in candidates if candidate.auc is not None),
            key=lambda candidate: candidate.auc,
            default=None,
        )
        if replacement is not None:
            replacement.is_active = True

    session.commit()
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
