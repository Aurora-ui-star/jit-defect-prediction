"""端点覆盖率探针（pytest 插件）。

用途：统计集成测试「实际打到」了哪些端点，作为报告里覆盖率的唯一依据。

为什么不在测试文件里用正则扫路径：
- 用例大量使用 f-string 拼路径（`f"/commits/{commit_hash}/szz"`），
  字符串里的单引号会让朴素正则提前截断，扫出来的结果不可信；
- 用例可能因前置条件不满足而提前 return，静态扫到的路径并不代表真的请求过。

做法：在 requests.Session.request 上挂一层记录，只记 (method, 归一化路径)，
跑完整轮用例后写成 JSON。报告直接读这份 JSON，数字与执行一一对应、可复现。

用法：
    pytest integration_test/scripts -p integration_test.tools.coverage_probe

或显式指定输出位置：
    IT_COVERAGE_OUT=integration_test/tools/endpoint_hits.json pytest ... -p ...

输出结构：
    {
      "generated_at": "...",
      "base_url": "...",
      "requests": 1234,                     # 实际发出的请求总数
      "endpoints": {"GET /api/v1/health": 5, ...}   # 每端点命中次数
    }
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

import requests

_HITS: dict[str, int] = {}
_TOTAL = [0]
_ORIGINAL = requests.Session.request


def _normalize(path: str) -> str:
    """把具体 id / hash 换成占位符，使不同实参归一到同一个端点。

    只替换「纯数字」与「长十六进制串」，不动固定段名，
    否则 `/repositories/{x}/samples` 与 `/repositories/{x}/sample-stats`
    会被抹成同一条，覆盖率就被虚增了。
    """
    parts = []
    for seg in path.split("/"):
        if not seg:
            parts.append(seg)
        elif seg.isdigit():
            parts.append("{param}")
        elif re.fullmatch(r"[0-9a-f]{7,40}", seg):
            parts.append("{param}")
        else:
            parts.append(seg)
    out = "/".join(parts)
    return re.sub(r"/{2,}", "/", out)


def _record(method: str, url: str) -> None:
    try:
        path = urlsplit(url).path
    except Exception:  # noqa: BLE001 - 记录失败不该影响用例
        return
    key = f"{method.upper()} {_normalize(path)}"
    _HITS[key] = _HITS.get(key, 0) + 1
    _TOTAL[0] += 1


def _patched(self, method, url, *args, **kwargs):  # noqa: ANN001, ANN201
    _record(method, str(url))
    return _ORIGINAL(self, method, url, *args, **kwargs)


def pytest_configure(config) -> None:  # noqa: ANN001
    requests.Session.request = _patched


def pytest_unconfigure(config) -> None:  # noqa: ANN001
    requests.Session.request = _ORIGINAL

    out = Path(
        os.environ.get(
            "IT_COVERAGE_OUT",
            str(Path(__file__).resolve().parent / "endpoint_hits.json"),
        )
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "base_url": os.environ.get("IT_BASE_URL", "http://127.0.0.1:8000"),
        "requests": _TOTAL[0],
        "endpoints": dict(sorted(_HITS.items())),
    }
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def pytest_report_header(config) -> str:  # noqa: ANN001
    return "端点覆盖率探针已启用：请求将被记录到 endpoint_hits.json"
