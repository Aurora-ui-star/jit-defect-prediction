# === AI 辅助说明 ===
# 本文件共 4 条测试用例
# [AI生成]：0 条
# [AI生成-人工修改]：4 条
# [手写]：0 条
# 使用工具：DeepSeek
# 提示词见：integration_test/prompts/integration_concurrency_01.docx
"""(苏雪燕) 集成测试：并发场景。

- 10 线程同时预测同一仓库：结果不串号；
- 两个仓库并发预测：不覆盖彼此数据；
- 并发提交训练：只有一个批次被执行，其余 409；
- 并发生成风险清单导出：行集一致。
"""

from __future__ import annotations

import concurrent.futures
import threading

import requests

from test_support.server import current_user_id, db_factory


def _seed_small_repository(backend, *, name: str, owner_id: int) -> int:
    """造一个小仓库（30 条已标注样本），复用已训练的模型。"""
    from datetime import datetime, timedelta

    from app.models.commit import Commit
    from app.models.feature_vector import FeatureVector
    from app.models.repository import Repository

    Session = db_factory(backend["db_path"])
    with Session() as session:
        repository = Repository(url=f"https://github.com/integration/{name}", status="DONE", owner_id=owner_id)
        session.add(repository)
        session.flush()
        for index in range(30):
            commit = Commit(
                repository_id=repository.id,
                commit_hash=f"{40000 + index:040x}",
                author="alice",
                committed_at=datetime(2025, 3, 1) + timedelta(hours=index),
                is_defect_introducing=index % 2 == 0,
            )
            session.add(commit)
            session.flush()
            session.add(
                FeatureVector(
                    commit_id=commit.id,
                    f1_ns=index % 5,
                    f2_nd=index % 3,
                    f3_nf=index % 4,
                    f4_entropy=0.2,
                    f5_la=index % 8,
                    f6_ld=index % 6,
                    f7_lt=index * 2,
                    f8_fix=index % 2 == 0,
                    f9_ndev=index % 5,
                    f10_age=float(index % 20),
                    f11_sexp=0.2,
                    f12_rexp=0.1,
                    f13_exp=0.5,
                    f14_nuc=index % 4,
                )
            )
        session.commit()
        return repository.id


# [AI生成-人工修改]
def test_it_c01_ten_threads_predict_same_repository(backend, auth, seeded) -> None:
    """10 个线程同时用同一模型预测同一仓库，响应不串号。"""
    repository_id = _seed_small_repository(backend, name="concurrency-same", owner_id=current_user_id(backend["base_url"], auth))
    barrier = threading.Barrier(10)

    def run() -> tuple[int, int, str]:
        barrier.wait(timeout=10)
        response = requests.post(
            f"{backend['base_url']}/api/v1/predictions/run",
            json={"model_run_id": seeded["model_id"], "repository_id": repository_id},
            headers=auth,
            timeout=60,
        )
        body = response.json()
        predicted = (body.get("data") or {}).get("predicted", -1)
        return response.status_code, predicted, response.text[:200]

    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(lambda _: run(), range(10)))

    statuses = [status for status, _, _ in results]
    assert all(status == 200 for status in statuses), [
        (status, body) for status, _, body in results if status != 200
    ]
    assert all(predicted == 30 for _, predicted, _ in results)
    total = requests.get(
        f"{backend['base_url']}/api/v1/repositories/{repository_id}/predictions",
        headers=auth,
        timeout=10,
    ).json()["data"]["total"]
    assert total == 30
    success = statuses.count(200)
    print(f"IT-C01：10 线程 / 迭代 10 次 / 成功 {success} / 失败 {len(statuses) - success}")


# [AI生成-人工修改]
def test_it_c02_concurrent_predict_two_repositories(backend, auth, seeded) -> None:
    """两个仓库并发预测，结果按仓库隔离，不覆盖彼此数据。"""
    repo_a = _seed_small_repository(backend, name="concurrency-a", owner_id=current_user_id(backend["base_url"], auth))
    repo_b = _seed_small_repository(backend, name="concurrency-b", owner_id=current_user_id(backend["base_url"], auth))
    barrier = threading.Barrier(2)

    def run(repository_id: int) -> tuple[int, int, int]:
        barrier.wait(timeout=10)
        response = requests.post(
            f"{backend['base_url']}/api/v1/predictions/run",
            json={"model_run_id": seeded["model_id"], "repository_id": repository_id},
            headers=auth,
            timeout=60,
        )
        data = response.json()["data"]
        return response.status_code, data["repository_id"], data["predicted"]

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(run, (repo_a, repo_b)))

    assert all(status == 200 for status, _, _ in results), results
    by_repo = {repository_id: predicted for _, repository_id, predicted in results}
    assert by_repo[repo_a] == 30
    assert by_repo[repo_b] == 30

    for repository_id in (repo_a, repo_b):
        total = requests.get(
            f"{backend['base_url']}/api/v1/repositories/{repository_id}/predictions",
            headers=auth,
            timeout=10,
        ).json()["data"]["total"]
        assert total == 30
    success = sum(1 for status, _, _ in results if status == 200)
    print(f"IT-C02：2 线程 / 迭代 2 次 / 成功 {success} / 失败 {len(results) - success}")


# [AI生成-人工修改]
def test_it_c03_concurrent_training_only_one_batch(backend, auth, seeded) -> None:
    """并发提交训练：只允许一个批次启动，其余返回 409。"""
    barrier = threading.Barrier(5)

    def run() -> int:
        barrier.wait(timeout=10)
        response = requests.post(
            f"{backend['base_url']}/api/v1/repositories/{seeded['repository_id']}/train",
            json={"models": ["dnn"], "train_ratio": 0.8, "epochs": 200},
            headers=auth,
            timeout=30,
        )
        return response.status_code

    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        statuses = list(pool.map(lambda _: run(), range(5)))

    assert statuses.count(200) == 1, statuses
    assert statuses.count(409) == 4, statuses
    print("IT-C03：5 线程 / 迭代 5 次 / 成功 1 / 冲突 409 4")


# [AI生成-人工修改]
def test_it_c04_concurrent_export(backend, auth, seeded) -> None:
    """并发生成风险清单导出，行集与总条数一致。"""
    url = f"{backend['base_url']}/api/v1/repositories/{seeded['repository_id']}/predictions/export"
    barrier = threading.Barrier(10)

    def run() -> int:
        barrier.wait(timeout=10)
        response = requests.get(url, headers=auth, timeout=30)
        assert response.status_code == 200
        return int(response.headers["X-Risk-Count"])

    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
        counts = list(pool.map(lambda _: run(), range(10)))

    assert len(set(counts)) == 1
    assert counts[0] > 0
    print(f"IT-C04：10 线程 / 迭代 10 次 / 成功 {len(counts)} / 失败 0")



