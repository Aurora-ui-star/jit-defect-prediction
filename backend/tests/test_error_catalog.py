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
    """错误码数量必须与设计文档 2.2 的表一致。

    这条测试的价值在于**逼着人同步文档**：新增错误码时它会红，
    提示「你还要去改《产品设计文档》2.2」。

    变更记录：
    - 15 条：v0.2 基线
    - 16 条：新增 PERIOD_INVALID（趋势图下钻的时间桶标识非法，400）
    """
    assert len(ErrorCode) == 16


def test_dataset_and_feature_set_error_codes() -> None:
    """v0.3 新增的 5 个错误码及其 HTTP 状态。"""
    assert HTTP_STATUS[ErrorCode.INVALID_FEATURE_SET] == 400
    assert HTTP_STATUS[ErrorCode.DATASET_NOT_FOUND] == 404
    assert HTTP_STATUS[ErrorCode.DATASET_ALREADY_IMPORTED] == 409
    assert HTTP_STATUS[ErrorCode.FEATURE_NOT_READY] == 409
    assert HTTP_STATUS[ErrorCode.DATASET_QUALITY_CHECK_FAILED] == 422


def test_period_invalid_error_code() -> None:
    """时间桶标识非法：400（客户端传错参数，不是服务端问题）。"""
    assert HTTP_STATUS[ErrorCode.PERIOD_INVALID] == 400
    assert ERROR_MESSAGES[ErrorCode.PERIOD_INVALID] == "时间桶标识非法"


def test_failure_envelope_shape() -> None:
    """失败响应信封：code 为错误码字符串、data 为 null。"""
    body = failure(ErrorCode.INVALID_FEATURE_SET)

    assert body["code"] == "INVALID_FEATURE_SET"
    assert body["message"] == ERROR_MESSAGES[ErrorCode.INVALID_FEATURE_SET]
    assert body["data"] is None
    assert body["traceId"]
