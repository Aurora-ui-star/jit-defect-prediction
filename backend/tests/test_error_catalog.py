"""全局错误码表的一致性测试（与《产品设计文档》2.2 错误码表对齐）。"""

from __future__ import annotations

from app.core.errors import ERROR_MESSAGES, HTTP_STATUS, ErrorCode, failure


def test_every_error_code_has_status_and_message() -> None:
    """每个错误码都必须登记 HTTP 状态与默认中文消息。"""
    for code in ErrorCode:
        assert code in HTTP_STATUS, f"{code} 缺少 HTTP 状态"
        assert code in ERROR_MESSAGES, f"{code} 缺少默认消息"
        assert ERROR_MESSAGES[code].strip()


def test_error_code_count_matches_design_doc() -> None:
    """设计文档 2.2 表 15 条 + 登录 3 条 + 模型管理 2 条 + 清洗 2 条 + 指标非法 1 条 + 数据集缺特征 1 条
    + CSV 预测格式非法 1 条，外加多租户等新增码；移除 QUOTA_EXCEEDED 后共 33 条。"""
    assert len(ErrorCode) == 33


def test_dataset_and_feature_set_error_codes() -> None:
    """v0.3 新增的 5 个错误码及其 HTTP 状态。"""
    assert HTTP_STATUS[ErrorCode.INVALID_FEATURE_SET] == 400
    assert HTTP_STATUS[ErrorCode.DATASET_NOT_FOUND] == 404
    assert HTTP_STATUS[ErrorCode.DATASET_ALREADY_IMPORTED] == 409
    assert HTTP_STATUS[ErrorCode.FEATURE_NOT_READY] == 409
    assert HTTP_STATUS[ErrorCode.DATASET_QUALITY_CHECK_FAILED] == 422


def test_failure_envelope_shape() -> None:
    """失败响应信封：code 为错误码字符串、data 为 null。"""
    body = failure(ErrorCode.INVALID_FEATURE_SET)

    assert body["code"] == "INVALID_FEATURE_SET"
    assert body["message"] == ERROR_MESSAGES[ErrorCode.INVALID_FEATURE_SET]
    assert body["data"] is None
    assert body["traceId"]
