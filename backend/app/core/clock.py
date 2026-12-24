"""统一的当前时间函数。

库内所有时间字段（UTC 且不带时区）都应由这里取时间，避免各模块各写一份
`datetime.now(UTC).replace(tzinfo=None)`。
"""

from __future__ import annotations

from datetime import UTC, datetime


def utc_now() -> datetime:
    """返回 UTC 且不带时区的当前时间，与库内其余时间字段同口径。"""
    return datetime.now(UTC).replace(tzinfo=None)
