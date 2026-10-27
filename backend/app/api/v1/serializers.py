"""接口层的序列化公共工具。"""

from __future__ import annotations

from datetime import UTC, datetime


def iso_utc(value: datetime | None) -> str | None:
    """把数据库里的时间序列化为**带 UTC 标记**的 ISO 8601 字符串。

    ## 为什么必须带时区

    库里所有时间都以 UTC 存储（`ingest.py` / `worker.py` 统一用
    `datetime.now(UTC).replace(tzinfo=None)` 写入）。若直接 `value.isoformat()`，
    得到的是 `2026-10-27T13:17:53` 这种**没有时区信息的朴素字符串**；浏览器
    `Date.parse` 会按**本地时区**解释它，于是同一个时刻在东八区凭空偏移 8 小时。

    症状：进度心跳明明在 2 秒前，前端却显示「可能已停止（8 小时无进展）」。

    所以这里统一补上 `+00:00`。已经是 aware 的值原样保留时区，不做二次转换。
    """
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.isoformat()
