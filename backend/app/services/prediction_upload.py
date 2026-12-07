"""用上传的 CSV 提交清单做预测。

与「选择仓库预测」的区别：样本不在库里，特征必须随文件提供。
为保持口径一致，CSV 需要包含 Kamei 14 维特征（短名 `NS`…`NUC` 或列名 `f1_ns`…`f14_nuc`），
后端用模型自带的归一化区间变换后推理，不写入 `prediction` 表。
"""

from __future__ import annotations

import csv
import io
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode
from app.models.feature_vector import FeatureSet
from app.models.model_run import ModelRun
from app.models.prediction import classify_risk
from app.offline.artifact import load_model
from app.offline.features import ALL_FEATURES, FEATURE_TO_COLUMN
from app.offline.normalization import scale_for_model
from app.offline.pipeline import HISTORY_STEPS
from app.services.model_management import models_dir
from app.services.thresholds import current_threshold

#: 与数据集上传保持一致的上限
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_ROWS = 50_000

_COMMIT_HEADERS = ("commit_hash", "commit", "hash")


def _normalize_header(name: str | None) -> str:
    return (name or "").strip().lstrip("\ufeff").lower()


def _resolve_columns(fieldnames: list[str] | None) -> tuple[str, dict[str, str]]:
    """解析表头：提交列 + 14 维特征列（短名或 fN_xxx 列名均可）。"""
    headers = {_normalize_header(name): name for name in (fieldnames or [])}
    commit_header = next((headers[key] for key in _COMMIT_HEADERS if key in headers), None)

    columns: dict[str, str] = {}
    missing: list[str] = []
    for name in ALL_FEATURES:
        candidates = {_normalize_header(name), _normalize_header(FEATURE_TO_COLUMN[name])}
        found = next((headers[item] for item in candidates if item in headers), None)
        if found is None:
            missing.append(name)
        else:
            columns[name] = found

    if commit_header is None:
        missing.insert(0, "commit_hash")
    if missing:
        raise ApiError(
            ErrorCode.PREDICTION_UPLOAD_INVALID,
            "预测文件缺少列：" + "、".join(missing),
        )
    return commit_header, columns


def predict_from_csv(session: Session, *, model_run_id: int, content: bytes) -> dict:
    """用指定模型给 CSV 中的提交打分；返回逐行概率与高风险统计。"""
    model = session.get(ModelRun, model_run_id)
    if model is None:
        raise ApiError(ErrorCode.MODEL_RUN_NOT_FOUND)
    if model.feature_set != FeatureSet.KAMEI14.value:
        raise ApiError(
            ErrorCode.FEATURE_SET_MISMATCH,
            "CSV 预测只支持 Kamei 14 维特征的模型；语义特征无法从 CSV 提供",
        )

    artifact = Path(models_dir()) / f"{model.id}.pkl"
    if not artifact.is_file():
        raise ApiError(ErrorCode.PREDICTION_NOT_READY, "模型产物不存在，请重新训练该模型")

    if len(content) > MAX_UPLOAD_BYTES:
        raise ApiError(
            ErrorCode.PREDICTION_UPLOAD_INVALID,
            f"预测文件超过 {MAX_UPLOAD_BYTES // 1024 // 1024} MB 上限",
        )
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ApiError(
            ErrorCode.PREDICTION_UPLOAD_INVALID, "预测文件必须是 UTF-8 编码的 CSV"
        ) from exc

    reader = csv.DictReader(io.StringIO(text))
    commit_header, columns = _resolve_columns(reader.fieldnames)
    names = list(ALL_FEATURES)

    valid: list[tuple[str, list[float]]] = []
    skipped = 0
    for index, row in enumerate(reader):
        if index >= MAX_ROWS:
            raise ApiError(
                ErrorCode.PREDICTION_UPLOAD_INVALID,
                f"预测文件行数超过上限 {MAX_ROWS}",
            )
        commit_hash = str(row.get(commit_header) or "").strip()
        if not commit_hash:
            skipped += 1
            continue
        try:
            values = [float(str(row.get(columns[name]) or "").strip()) for name in names]
        except (TypeError, ValueError):
            skipped += 1
            continue
        valid.append((commit_hash, values))

    if not valid:
        raise ApiError(
            ErrorCode.PREDICTION_UPLOAD_INVALID,
            "没有可预测的有效行（需要 commit_hash 与 14 维特征）",
        )

    features = scale_for_model(names, [values for _, values in valid], model)
    pad = [0.0] * (HISTORY_STEPS * len(ALL_FEATURES))
    history = [pad for _ in valid]
    probabilities = load_model(artifact).predict_proba(features, history=history)
    threshold = current_threshold(session)

    rows = [
        {
            "commit_hash": commit_hash,
            "risk_probability": float(probability),
            "risk_level": classify_risk(float(probability), threshold).value,
        }
        for (commit_hash, _), probability in zip(valid, probabilities, strict=True)
    ]
    rows.sort(key=lambda item: item["risk_probability"], reverse=True)
    high_risk = sum(1 for row in rows if row["risk_level"] == "HIGH")

    return {
        "model_run_id": model.id,
        "model_name": model.name,
        "feature_set": model.feature_set,
        "predicted": len(rows),
        "skipped": skipped,
        "high_risk": high_risk,
        "rows": rows,
    }


__all__ = ["MAX_ROWS", "MAX_UPLOAD_BYTES", "predict_from_csv"]
