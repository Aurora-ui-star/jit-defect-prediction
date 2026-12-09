"""全局错误码与统一响应信封。

响应结构（见《产品设计文档》2.1 通用约定）::

    { "code": 0, "message": "ok", "data": {...}, "traceId": "..." }

code 为 0 表示成功；失败时 code 为全局错误码表中的字符串常量。
"""

from __future__ import annotations

import uuid
from enum import StrEnum
from typing import Any


class ErrorCode(StrEnum):
    """全局错误码（与《产品设计文档》2.2 错误码表一致）。"""

    INVALID_URL = "INVALID_URL"
    MAX_COMMITS_OUT_OF_RANGE = "MAX_COMMITS_OUT_OF_RANGE"
    REPO_UNREACHABLE = "REPO_UNREACHABLE"
    REPOSITORY_NOT_FOUND = "REPOSITORY_NOT_FOUND"
    COMMIT_NOT_FOUND = "COMMIT_NOT_FOUND"
    PREDICTION_NOT_READY = "PREDICTION_NOT_READY"
    REPO_ALREADY_ANALYZING = "REPO_ALREADY_ANALYZING"
    TRAINING_CONCURRENCY_LIMIT = "TRAINING_CONCURRENCY_LIMIT"
    QUOTA_EXCEEDED = "QUOTA_EXCEEDED"
    TASK_DISPATCH_FAILED = "TASK_DISPATCH_FAILED"
    RATE_LIMITED = "RATE_LIMITED"
    INTERNAL_ERROR = "INTERNAL_ERROR"
    INVALID_FEATURE_SET = "INVALID_FEATURE_SET"
    INVALID_METRIC = "INVALID_METRIC"
    DATASET_NOT_FOUND = "DATASET_NOT_FOUND"
    DATASET_ALREADY_IMPORTED = "DATASET_ALREADY_IMPORTED"
    FEATURE_NOT_READY = "FEATURE_NOT_READY"
    DATASET_QUALITY_CHECK_FAILED = "DATASET_QUALITY_CHECK_FAILED"
    UNAUTHORIZED = "UNAUTHORIZED"
    FORBIDDEN = "FORBIDDEN"
    INVALID_CREDENTIALS = "INVALID_CREDENTIALS"
    USERNAME_TAKEN = "USERNAME_TAKEN"
    MODEL_RUN_NOT_FOUND = "MODEL_RUN_NOT_FOUND"
    MODEL_ACTIVE = "MODEL_ACTIVE"
    CLEANING_OPTION_INVALID = "CLEANING_OPTION_INVALID"
    FEATURE_UNKNOWN = "FEATURE_UNKNOWN"
    DATASET_UPLOAD_INVALID = "DATASET_UPLOAD_INVALID"
    TRAIN_CONFIG_INVALID = "TRAIN_CONFIG_INVALID"
    INSUFFICIENT_LABELED_SAMPLES = "INSUFFICIENT_LABELED_SAMPLES"
    TRAINING_BATCH_NOT_FOUND = "TRAINING_BATCH_NOT_FOUND"
    THRESHOLD_INVALID = "THRESHOLD_INVALID"
    FEATURE_SET_MISMATCH = "FEATURE_SET_MISMATCH"
    DATASET_FEATURES_MISSING = "DATASET_FEATURES_MISSING"
    PREDICTION_UPLOAD_INVALID = "PREDICTION_UPLOAD_INVALID"


HTTP_STATUS: dict[ErrorCode, int] = {
    ErrorCode.INVALID_URL: 400,
    ErrorCode.MAX_COMMITS_OUT_OF_RANGE: 400,
    ErrorCode.REPO_UNREACHABLE: 400,
    ErrorCode.REPOSITORY_NOT_FOUND: 404,
    ErrorCode.COMMIT_NOT_FOUND: 404,
    ErrorCode.PREDICTION_NOT_READY: 409,
    ErrorCode.REPO_ALREADY_ANALYZING: 409,
    ErrorCode.TRAINING_CONCURRENCY_LIMIT: 409,
    ErrorCode.QUOTA_EXCEEDED: 403,
    ErrorCode.TASK_DISPATCH_FAILED: 503,
    ErrorCode.RATE_LIMITED: 429,
    ErrorCode.INTERNAL_ERROR: 500,
    ErrorCode.INVALID_FEATURE_SET: 400,
    ErrorCode.INVALID_METRIC: 400,
    ErrorCode.DATASET_NOT_FOUND: 404,
    ErrorCode.DATASET_ALREADY_IMPORTED: 409,
    ErrorCode.FEATURE_NOT_READY: 409,
    ErrorCode.DATASET_QUALITY_CHECK_FAILED: 422,
    ErrorCode.UNAUTHORIZED: 401,
    ErrorCode.FORBIDDEN: 403,
    ErrorCode.INVALID_CREDENTIALS: 401,
    ErrorCode.USERNAME_TAKEN: 409,
    ErrorCode.MODEL_RUN_NOT_FOUND: 404,
    ErrorCode.MODEL_ACTIVE: 409,
    ErrorCode.CLEANING_OPTION_INVALID: 400,
    ErrorCode.FEATURE_UNKNOWN: 400,
    ErrorCode.DATASET_UPLOAD_INVALID: 400,
    ErrorCode.TRAIN_CONFIG_INVALID: 400,
    ErrorCode.INSUFFICIENT_LABELED_SAMPLES: 422,
    ErrorCode.TRAINING_BATCH_NOT_FOUND: 404,
    ErrorCode.THRESHOLD_INVALID: 400,
    ErrorCode.FEATURE_SET_MISMATCH: 400,
    ErrorCode.DATASET_FEATURES_MISSING: 422,
    ErrorCode.PREDICTION_UPLOAD_INVALID: 400,
}

ERROR_MESSAGES: dict[ErrorCode, str] = {
    ErrorCode.INVALID_URL: "仓库地址格式非法",
    ErrorCode.MAX_COMMITS_OUT_OF_RANGE: "提交数上限超出允许范围",
    ErrorCode.REPO_UNREACHABLE: "仓库不可访问或非公开",
    ErrorCode.REPOSITORY_NOT_FOUND: "仓库不存在",
    ErrorCode.COMMIT_NOT_FOUND: "提交哈希不存在",
    ErrorCode.PREDICTION_NOT_READY: "预测结果尚未生成",
    ErrorCode.REPO_ALREADY_ANALYZING: "该仓库正在分析中",
    ErrorCode.TRAINING_CONCURRENCY_LIMIT: "训练任务过多，请稍后再试",
    ErrorCode.QUOTA_EXCEEDED: "已达到配额上限",
    ErrorCode.TASK_DISPATCH_FAILED: "分析任务投递失败",
    ErrorCode.RATE_LIMITED: "请求过于频繁",
    ErrorCode.INTERNAL_ERROR: "服务内部错误",
    ErrorCode.INVALID_FEATURE_SET: "特征集取值非法",
    ErrorCode.INVALID_METRIC: "评价指标名非法",
    ErrorCode.DATASET_NOT_FOUND: "公开数据集不存在",
    ErrorCode.DATASET_ALREADY_IMPORTED: "该数据集已导入",
    ErrorCode.FEATURE_NOT_READY: "特征尚未计算完成",
    ErrorCode.DATASET_QUALITY_CHECK_FAILED: "数据集质量校验未通过",
    ErrorCode.UNAUTHORIZED: "未登录或登录已过期",
    ErrorCode.INVALID_CREDENTIALS: "用户名或密码错误",
    ErrorCode.USERNAME_TAKEN: "用户名已被占用",
    ErrorCode.MODEL_RUN_NOT_FOUND: "模型记录不存在",
    ErrorCode.MODEL_ACTIVE: "该模型是当前生效模型，请先切换后再删除",
    ErrorCode.CLEANING_OPTION_INVALID: "清洗步骤取值非法",
    ErrorCode.FEATURE_UNKNOWN: "未知特征名",
    ErrorCode.DATASET_UPLOAD_INVALID: "上传文件格式不正确",
    ErrorCode.TRAIN_CONFIG_INVALID: "训练配置取值非法",
    ErrorCode.INSUFFICIENT_LABELED_SAMPLES: "已标注样本不足，无法训练",
    ErrorCode.TRAINING_BATCH_NOT_FOUND: "训练批次不存在",
    ErrorCode.THRESHOLD_INVALID: "风险阈值取值非法",
    ErrorCode.FEATURE_SET_MISMATCH: "模型与目标仓库的特征集不匹配",
    ErrorCode.DATASET_FEATURES_MISSING: "数据集缺少自带特征，无法独立训练",
    ErrorCode.PREDICTION_UPLOAD_INVALID: "预测文件格式不正确",
    ErrorCode.FORBIDDEN: "没有权限执行该操作",
}


class ApiError(Exception):
    """业务异常：由全局异常处理器转换为统一响应信封。"""

    def __init__(
        self,
        code: ErrorCode,
        message: str | None = None,
        status_code: int | None = None,
    ) -> None:
        self.code = code
        self.message = message or ERROR_MESSAGES.get(code, str(code))
        self.status_code = status_code or HTTP_STATUS.get(code, 500)
        super().__init__(self.message)


def new_trace_id() -> str:
    """生成一次请求的追踪标识。"""
    return uuid.uuid4().hex


def success(data: Any = None) -> dict[str, Any]:
    """构造成功响应信封。"""
    return {"code": 0, "message": "ok", "data": data, "traceId": new_trace_id()}


def failure(code: ErrorCode, message: str | None = None) -> dict[str, Any]:
    """构造失败响应信封。"""
    return {
        "code": str(code),
        "message": message or ERROR_MESSAGES.get(code, str(code)),
        "data": None,
        "traceId": new_trace_id(),
    }
