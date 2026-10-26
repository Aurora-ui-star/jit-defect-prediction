"""性能基准脚本（任务 10.7 / 10.8 的真实环境实测入口）。

与 `tests/test_performance.py` 的分工：
- 单元测试跑 SQLite 内存库，结论是「实现没有明显退化」的快速防线；
- 本脚本跑**真实 MySQL + 真实 HTTP**，输出可直接粘贴进测试报告的数据。

用法::

    # 1) 先启动后端与数据库（docker compose up -d mysql backend）
    # 2) 造 2000 条样本数据并压测
    python -m scripts.bench_perf --base-url http://localhost:8000 --size 2000 --samples 50

    # 只造数不压测
    python -m scripts.bench_perf --seed-only
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from urllib.parse import urljoin

import httpx

#: 规格 NF-1 的列表接口 P95 上限（毫秒）
P95_BUDGET_MS = 2000


def _percentile(values: list[float], pct: float) -> float:
    """线性插值求分位数（口径与测试中的实现一致）。"""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (len(ordered) - 1) * pct / 100.0
    low = int(rank)
    high = min(low + 1, len(ordered) - 1)
    weight = rank - low
    return ordered[low] * (1 - weight) + ordered[high] * weight


def _measure(client: httpx.Client, url: str, *, samples: int, params: dict | None = None) -> dict:
    """重复请求并返回耗时统计（毫秒）。"""
    timings: list[float] = []
    statuses: set[int] = set()
    for _ in range(samples):
        started = time.perf_counter()
        response = client.get(url, params=params)
        timings.append((time.perf_counter() - started) * 1000.0)
        statuses.add(response.status_code)
    return {
        "samples": samples,
        "statuses": sorted(statuses),
        "p50_ms": round(_percentile(timings, 50), 1),
        "p95_ms": round(_percentile(timings, 95), 1),
        "mean_ms": round(statistics.fmean(timings), 1),
        "max_ms": round(max(timings), 1),
        "min_ms": round(min(timings), 1),
        "qps": round(1000.0 / statistics.fmean(timings), 1),
    }


def bench(base_url: str, repository_id: int, *, samples: int) -> dict:
    """对关键接口逐一压测并汇总结果。"""
    base = base_url.rstrip("/") + "/"
    results: dict[str, dict] = {}

    with httpx.Client(base_url=base, timeout=60.0) as client:
        targets = {
            "api02_repository_list": ("api/v1/repositories", None),
            "api03_risk_list": (
                f"api/v1/repositories/{repository_id}/predictions",
                None,
            ),
            "api03_risk_list_filtered": (
                f"api/v1/repositories/{repository_id}/predictions",
                {"risk_level": "HIGH", "sort": "risk_desc", "page": 1, "size": 20},
            ),
            "api03_risk_list_last_page": (
                f"api/v1/repositories/{repository_id}/predictions",
                {"page": 100, "size": 20},
            ),
            "api05_trend": (f"api/v1/repositories/{repository_id}/trend", None),
            "api08_sample_export": (
                f"api/v1/repositories/{repository_id}/samples/export",
                None,
            ),
        }
        for name, (path, params) in targets.items():
            url = urljoin(base, path)
            stats = _measure(client, url, samples=samples, params=params)
            results[name] = stats
            print(
                f"{name:32s} p50={stats['p50_ms']:>7.1f}ms "
                f"p95={stats['p95_ms']:>7.1f}ms "
                f"mean={stats['mean_ms']:>7.1f}ms "
                f"qps={stats['qps']:>7.1f} status={stats['statuses']}"
            )

    return results


def _verdict(results: dict) -> tuple[bool, list[str]]:
    """按 NF-1 判定是否达标，返回 (是否通过, 未达标项说明)。"""
    problems: list[str] = []
    for name, stats in results.items():
        if any(status >= 400 for status in stats["statuses"]):
            problems.append(f"{name}: 返回非 2xx {stats['statuses']}，数据可能未准备好")
        elif stats["p95_ms"] >= P95_BUDGET_MS:
            problems.append(f"{name}: P95 {stats['p95_ms']}ms ≥ 预算 {P95_BUDGET_MS}ms")
    return not problems, problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="性能基准（10.7 / 10.8）")
    parser.add_argument("--base-url", default="http://localhost:8000", help="后端地址")
    parser.add_argument("--repository-id", type=int, required=False, help="要压测的仓库 ID")
    parser.add_argument("--samples", type=int, default=50, help="每个接口采样次数")
    parser.add_argument("--json-out", help="把结果写入 JSON 文件")
    args = parser.parse_args(argv)

    if args.repository_id is None:
        print("请用 --repository-id 指定一个已完成分析的仓库", file=sys.stderr)
        return 2

    results = bench(args.base_url, args.repository_id, samples=args.samples)
    passed, problems = _verdict(results)

    print()
    print(f"NF-1 判定：{'通过' if passed else '未通过'}（P95 预算 {P95_BUDGET_MS}ms）")
    for problem in problems:
        print(f"  - {problem}")

    payload = {
        "base_url": args.base_url,
        "repository_id": args.repository_id,
        "p95_budget_ms": P95_BUDGET_MS,
        "passed": passed,
        "problems": problems,
        "results": results,
    }
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        print(f"结果已写入 {args.json_out}")

    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
