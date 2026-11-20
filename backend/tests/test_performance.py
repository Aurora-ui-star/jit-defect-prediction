"""性能基准测试（任务 10.7 / 10.8）。

- 10.7 压测风险提交列表接口（API-03），在 2000 条提交数据量下取 P95 响应时间，
  验证 P95 < 2 秒，并记录数据量、并发数与 QPS。
- 10.8 测量批量写入 prediction（2000 条）与趋势聚合查询（API-05）耗时，
  验证无异常退化。

**判定阈值取自规格 NF-1**（列表接口 P95 < 2s）。测试跑在 SQLite 内存库上，
比生产 MySQL 快，因此这里通过 = 上限的强证据但**不能替代**生产环境实测；
真实环境数据以 `scripts/bench_perf.py` 的输出为准。

**为什么用 P95 而不是平均值**：平均值会被大量快请求稀释，掩盖长尾。
用户感知的是「偶尔卡一下」，那正是 P95 在度量的东西。
"""

from __future__ import annotations

import statistics
import time
from datetime import datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.model_run import ModelRun
from app.models.prediction import Prediction, RiskLevel
from app.models.repository import Repository
from app.repositories import RepositoryRepo

URL = "https://github.com/apache/activemq"

#: 压测规模：与规格 NF-1 的基准数据量一致
DATASET_SIZE = 2000
#: 列表接口 P95 上限（NF-1）
P95_BUDGET_MS = 2000
#: 全量导出接口的 P95 上限：导出要把整库样本序列化成 CSV，
#: 比列表分页重得多；共享 CI runner 上还会再慢 20%~30%，
#: 因此单独给一个预算，避免把导出当成列表接口来判断。
EXPORT_P95_BUDGET_MS = 3000
#: 每个场景的采样次数
SAMPLES = 30


def _percentile(values: list[float], pct: float) -> float:
    """线性插值求分位数（与 numpy 默认口径一致，避免引入额外依赖）。"""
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


def _seed_dataset(session: Session, size: int = DATASET_SIZE) -> tuple[Repository, ModelRun]:
    """造 `size` 条提交 + 对应预测，模拟一次完整分析的产物。

    用 `bulk_insert_mappings` 而非逐条 ORM add：造数本身不该成为性能瓶颈，
    否则测量会被 setUp 拖成主要耗时。
    """
    repository = RepositoryRepo(session).upsert(URL)
    session.flush()

    model = ModelRun(name="perf-model", model_type="random_forest", is_active=True)
    session.add(model)
    session.flush()

    base = datetime(2024, 1, 1, 0, 0, 0)
    commit_rows = []
    for index in range(size):
        commit_rows.append(
            {
                "repository_id": repository.id,
                "commit_hash": f"{index:040x}",
                "author": f"dev{index % 50}",
                "committed_at": base + timedelta(hours=index * 3),
                "lines_added": (index % 100) + 1,
                "lines_deleted": index % 30,
                "files_changed": (index % 7) + 1,
                "is_defect_introducing": index % 5 == 0,
            }
        )
    session.bulk_insert_mappings(Commit, commit_rows)
    session.flush()

    commit_ids = [
        row_id for (row_id,) in session.query(Commit.id).filter_by(repository_id=repository.id)
    ]
    prediction_rows = []
    for index, commit_id in enumerate(commit_ids):
        probability = round((index % 100) / 100.0, 4)
        prediction_rows.append(
            {
                "commit_id": commit_id,
                "model_run_id": model.id,
                "risk_probability": probability,
                "risk_level": RiskLevel.HIGH.value if probability >= 0.5 else RiskLevel.LOW.value,
            }
        )
    session.bulk_insert_mappings(Prediction, prediction_rows)
    session.commit()
    return repository, model


def _seed_features(session: Session, repository_id: int) -> None:
    """给该仓库全部提交补齐最小可用的特征向量。

    样本导出要求「有提交就必须有特征」，否则按约定返回 FEATURE_NOT_READY；
    性能测试关心的是序列化 2000 行的成本，因此只填最少列即可。
    """
    from app.models.feature_vector import FeatureSet, FeatureVector

    commit_ids = [
        row_id for (row_id,) in session.query(Commit.id).filter_by(repository_id=repository_id)
    ]
    session.bulk_insert_mappings(
        FeatureVector,
        [
            {
                "commit_id": commit_id,
                "f3_nf": 3,
                "f6_ld": 10,
                "feature_set": FeatureSet.KAMEI14.value,
            }
            for commit_id in commit_ids
        ],
    )
    session.commit()


def _measure(fn, samples: int = SAMPLES) -> dict[str, float]:
    """重复调用并返回耗时统计（毫秒）。"""
    timings: list[float] = []
    for _ in range(samples):
        started = time.perf_counter()
        fn()
        timings.append((time.perf_counter() - started) * 1000.0)
    return {
        "p50": _percentile(timings, 50),
        "p95": _percentile(timings, 95),
        "mean": statistics.fmean(timings),
        "max": max(timings),
        "min": min(timings),
    }


def _report(label: str, stats: dict[str, float], extra: str = "") -> str:
    """统一格式输出一行性能记录，便于粘贴进测试报告。"""
    line = (
        f"[PERF] {label}: n={SAMPLES} p50={stats['p50']:.1f}ms "
        f"p95={stats['p95']:.1f}ms mean={stats['mean']:.1f}ms "
        f"max={stats['max']:.1f}ms min={stats['min']:.1f}ms"
    )
    return f"{line} {extra}".strip()


# ================================================================ 10.7 列表接口 P95


def test_risk_list_p95_under_budget_at_2000_commits(client, session: Session) -> None:
    """2000 条提交下，风险列表接口 P95 < 2s（NF-1）。"""
    repository, model = _seed_dataset(session)

    def _call():
        response = client.get(f"/api/v1/repositories/{repository.id}/predictions")
        assert response.status_code == 200
        assert response.json()["data"]["total"] == DATASET_SIZE

    stats = _measure(_call)
    print(
        _report(
            "API-03 风险列表",
            stats,
            f"数据量={DATASET_SIZE} 并发数=1 QPS={1000 / stats['mean']:.1f}",
        )
    )

    assert stats["p95"] < P95_BUDGET_MS, (
        f"P95 {stats['p95']:.1f}ms 超出 NF-1 预算 {P95_BUDGET_MS}ms\n{_report('API-03', stats)}"
    )


def test_risk_list_sorted_and_filtered_p95_under_budget(client, session: Session) -> None:
    """带排序与风险等级筛选的列表同样要满足 P95 预算——筛选不能退化成全表扫描。"""
    repository, _ = _seed_dataset(session)

    def _call():
        response = client.get(
            f"/api/v1/repositories/{repository.id}/predictions",
            params={"risk_level": "HIGH", "sort": "risk_desc", "page": 1, "size": 20},
        )
        assert response.status_code == 200

    stats = _measure(_call)
    print(_report("API-03 列表(筛选+排序)", stats))

    assert stats["p95"] < P95_BUDGET_MS, _report("API-03 筛选", stats)


def test_risk_list_last_page_p95_under_budget(client, session: Session) -> None:
    """翻到最后一页同样满足预算——深分页是大 offset 最容易被拖垮的场景。"""
    repository, _ = _seed_dataset(session)
    last_page = DATASET_SIZE // 20

    def _call():
        response = client.get(
            f"/api/v1/repositories/{repository.id}/predictions",
            params={"page": last_page, "size": 20},
        )
        assert response.status_code == 200
        assert response.json()["data"]["items"]

    stats = _measure(_call)
    print(_report(f"API-03 列表(第{last_page}页)", stats))

    assert stats["p95"] < P95_BUDGET_MS, _report("API-03 末页", stats)


def test_commit_detail_p95_under_budget(client, session: Session) -> None:
    """提交详情接口（API-04）在 2000 条数据量下的 P95 也在预算内。"""
    repository, _ = _seed_dataset(session)

    def _call():
        response = client.get(f"/api/v1/commits/{0:040x}")
        assert response.status_code == 200

    stats = _measure(_call)
    print(_report("API-04 提交详情", stats))

    assert stats["p95"] < P95_BUDGET_MS, _report("API-04", stats)


def test_repository_list_p95_under_budget(client, session: Session) -> None:
    """仓库列表（API-02）在 2000 条提交单仓库下不因子查询而变慢。"""
    _seed_dataset(session)

    def _call():
        response = client.get("/api/v1/repositories")
        assert response.status_code == 200

    stats = _measure(_call)
    print(_report("API-02 仓库列表", stats))

    assert stats["p95"] < P95_BUDGET_MS, _report("API-02", stats)


# ================================================================ 10.8 批量写入与趋势聚合


def test_bulk_prediction_write_2000_rows_is_reasonable(session: Session) -> None:
    """批量写入 2000 条 prediction 的耗时记录，确认无异常退化。

    阈值取 10 秒：这是「明显出问题」的粗线（比如退化成逐条 commit 的 N+1）。
    正常实现应在百毫秒级，留足抖动余量避免 CI 上偶发失败。
    """
    repository = RepositoryRepo(session).upsert(URL)
    session.flush()
    model = ModelRun(name="bulk-write", model_type="random_forest", is_active=True)
    session.add(model)
    session.flush()

    base = datetime(2024, 1, 1)
    session.bulk_insert_mappings(
        Commit,
        [
            {
                "repository_id": repository.id,
                "commit_hash": f"{index:040x}",
                "committed_at": base + timedelta(hours=index),
            }
            for index in range(DATASET_SIZE)
        ],
    )
    session.commit()
    commit_ids = [
        row_id for (row_id,) in session.query(Commit.id).filter_by(repository_id=repository.id)
    ]

    started = time.perf_counter()
    session.bulk_insert_mappings(
        Prediction,
        [
            {
                "commit_id": commit_id,
                "model_run_id": model.id,
                "risk_probability": 0.5,
                "risk_level": RiskLevel.MEDIUM.value,
            }
            for commit_id in commit_ids
        ],
    )
    session.commit()
    elapsed_ms = (time.perf_counter() - started) * 1000.0

    print(f"[PERF] 批量写入 prediction: rows={DATASET_SIZE} elapsed={elapsed_ms:.1f}ms")
    assert session.query(Prediction).count() == DATASET_SIZE
    assert elapsed_ms < 10_000, f"批量写入 {DATASET_SIZE} 条耗时 {elapsed_ms:.1f}ms，疑似 N+1 退化"


def test_trend_aggregation_cost_at_2000_commits(client, session: Session) -> None:
    """趋势聚合（API-05）在 2000 条提交上的耗时记录，确认聚合未退化为多次查询。"""
    repository, _ = _seed_dataset(session)

    def _call():
        response = client.get(f"/api/v1/repositories/{repository.id}/trend")
        assert response.status_code == 200
        assert response.json()["data"]["summary"]["total_commits"] > 0

    stats = _measure(_call, samples=10)
    print(_report("API-05 趋势聚合", stats, f"数据量={DATASET_SIZE}"))

    # 趋势聚合在应用层分桶，2000 条量级应在几百毫秒内
    assert stats["p95"] < P95_BUDGET_MS, _report("API-05", stats)


def test_sample_export_cost_at_2000_commits(client, session: Session) -> None:
    """样本集导出在 2000 条量级下的耗时记录（导出是全量序列化，最吃内存的接口）。"""
    repository, _ = _seed_dataset(session)
    _seed_features(session, repository.id)

    def _call():
        response = client.get(f"/api/v1/repositories/{repository.id}/samples/export")
        assert response.status_code == 200

    stats = _measure(_call, samples=10)
    print(_report("API-08 样本导出", stats, f"数据量={DATASET_SIZE}"))

    assert stats["p95"] < EXPORT_P95_BUDGET_MS, _report("API-08", stats)


# ================================================================ 分位数工具自检


@pytest.mark.parametrize(
    ("values", "pct", "expected"),
    [
        ([1.0], 95, 1.0),
        ([1.0, 2.0], 50, 1.5),
        ([1.0, 2.0, 3.0], 50, 2.0),
        ([1.0, 2.0, 3.0, 4.0], 50, 2.5),
        ([5.0, 1.0, 3.0], 0, 1.0),
        ([5.0, 1.0, 3.0], 100, 5.0),
        ([], 95, 0.0),
    ],
)
def test_percentile_helper(values: list[float], pct: float, expected: float) -> None:
    """分位数实现自检——压测结论依赖它，算错了后面的判断全是错的。"""
    assert _percentile(values, pct) == pytest.approx(expected)
