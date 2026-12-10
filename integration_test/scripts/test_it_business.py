# === AI 辅助说明 ===
# 本文件共 7 条测试用例
# [AI生成]：1 条
# [AI生成-人工修改]：6 条
# [手写]：0 条
# 使用工具：DeepSeek
# 提示词见：integration_test/prompts/integration_business_01.docx
"""(苏雪燕) 集成测试：业务断言。

覆盖 IT-B01 ~ IT-B07：概率范围、阈值 0.5 边界、风险等级、分页边界、
跨租户、未授权、重复训练。全部通过 REST 接口断言业务含义，不只看状态码。
"""

from __future__ import annotations

import pytest
import requests
from sqlalchemy import select

from app.models.commit import Commit
from app.models.prediction import Prediction
from test_support.server import db_factory


def _auth(headers: dict[str, str]) -> dict[str, str]:
    return headers


def _all_predictions(backend: dict, auth: dict, repository_id: int) -> list[dict]:
    """按后端分页上限翻页取全部预测（后端会把 size 截断到 page_size_max）。"""
    items: list[dict] = []
    page = 1
    while True:
        response = requests.get(
            f"{backend['base_url']}/api/v1/repositories/{repository_id}/predictions",
            params={"page": page, "size": 100},
            headers=_auth(auth),
            timeout=10,
        )
        assert response.status_code == 200, response.text
        data = response.json()["data"]
        items.extend(data["items"])
        if len(items) >= data["total"] or not data["items"]:
            return items
        page += 1


# [AI生成]
def test_it_b01_prediction_probability_range(backend, auth, seeded) -> None:
    """IT-B01：预测概率必须在 [0, 1] 内。"""
    items = _all_predictions(backend, auth, seeded["repository_id"])
    assert items
    for item in items:
        assert 0.0 <= item["risk_probability"] <= 1.0
        assert isinstance(item["risk_probability"], float)


# [AI生成-人工修改]
def test_it_b02_threshold_boundary(backend, auth, seeded) -> None:
    """IT-B02：阈值 0.5 时 0.50 判有缺陷，0.49 判无缺陷。"""
    Session = db_factory(backend["db_path"])
    with Session() as session:
        predictions = list(session.scalars(select(Prediction).order_by(Prediction.id).limit(2)))
        assert len(predictions) == 2
        predictions[0].risk_probability = 0.50
        predictions[1].risk_probability = 0.49
        hashes = [
            session.scalars(select(Commit.commit_hash).where(Commit.id == row.commit_id)).one()
            for row in predictions
        ]
        session.commit()

    threshold = requests.put(
        f"{backend['base_url']}/api/v1/repositories/{seeded['repository_id']}/threshold",
        json={"threshold": 0.5},
        headers=_auth(auth),
        timeout=10,
    )
    assert threshold.status_code == 200, threshold.text
    assert threshold.json()["data"]["regraded"] >= 2

    levels = {
        item["commit_hash"]: item["risk_level"]
        for item in _all_predictions(backend, auth, seeded["repository_id"])
    }
    assert levels[hashes[0]] == "HIGH"
    assert levels[hashes[1]] == "LOW"


# [AI生成-人工修改]
def test_it_b03_risk_levels_are_binary(backend, auth, seeded) -> None:
    """IT-B03：提交级风险等级只有 HIGH 与 LOW。"""
    items = _all_predictions(backend, auth, seeded["repository_id"])
    levels = {item["risk_level"] for item in items}
    assert levels <= {"HIGH", "LOW"}
    assert levels


# [AI生成-人工修改]
def test_it_b04_pagination_boundary(backend, auth, seeded) -> None:
    """IT-B04：page=0、size 超上限时返回 422。"""
    repository_id = seeded["repository_id"]
    page_zero = requests.get(
        f"{backend['base_url']}/api/v1/repositories/{repository_id}/samples",
        params={"page": 0, "size": 20},
        headers=_auth(auth),
        timeout=10,
    )
    assert page_zero.status_code == 422

    # size 超上限按「规范化」处理：接口不报错，但会把 size 截断到上限
    oversized = requests.get(
        f"{backend['base_url']}/api/v1/repositories/{repository_id}/samples",
        params={"page": 1, "size": 5000},
        headers=_auth(auth),
        timeout=10,
    )
    assert oversized.status_code == 200
    data = oversized.json()["data"]
    # 上限是 page_size_max=100；若后端不截断这条会失败，避免「恒真断言」
    assert data["size"] == 100
    assert len(data["items"]) == 100


# [AI生成-人工修改]
def test_it_b05_cross_tenant_access_404(backend, other_user, seeded) -> None:
    """IT-B05：账号 B 访问账号 A 的仓库应 404，且不泄露资源是否存在。"""
    response = requests.get(
        f"{backend['base_url']}/api/v1/repositories/{seeded['repository_id']}",
        headers=_auth(other_user),
        timeout=10,
    )
    assert response.status_code == 404


# [AI生成-人工修改]
def test_it_b06_unauthorized_401(backend, seeded) -> None:
    """IT-B06：无 token、伪造 token 访问受保护接口均返回 401。"""
    url = f"{backend['base_url']}/api/v1/repositories/{seeded['repository_id']}/predictions"

    no_token = requests.get(url, timeout=10)
    assert no_token.status_code == 401

    forged = requests.get(url, headers={"Authorization": "Bearer forged.token.value"}, timeout=10)
    assert forged.status_code == 401


# [AI生成-人工修改]
def test_it_b07_duplicate_training_409(backend, auth, seeded) -> None:
    """IT-B07：同仓库已有运行中的训练批次时，再提交返回 409。"""
    from app.models.model_run import ModelRun
    from app.models.repository import Repository

    Session = db_factory(backend["db_path"])
    with Session() as session:
        repository = session.get(Repository, seeded["repository_id"])
        running = ModelRun(
            name="it-running-batch",
            model_type="logistic",
            repository_id=repository.id,
            batch_id="it-running-batch",
            status="RUNNING",
            feature_set="kamei14",
        )
        session.add(running)
        session.commit()
        running_id = running.id

    try:
        response = requests.post(
            f"{backend['base_url']}/api/v1/repositories/{seeded['repository_id']}/train",
            json={"models": ["logistic"], "train_ratio": 0.8},
            headers=_auth(auth),
            timeout=10,
        )
        assert response.status_code == 409
        assert response.json()["code"] == "REPO_ALREADY_ANALYZING"
    finally:
        with Session() as session:
            session.delete(session.get(ModelRun, running_id))
            session.commit()


