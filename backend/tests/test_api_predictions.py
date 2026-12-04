"""API-03 查询风险提交列表 / API-04 查询提交详情测试（任务 7.3 / 7.4）。

覆盖：排序、筛选、分页越界、未就绪（PREDICTION_NOT_READY）、提交不存在
（COMMIT_NOT_FOUND）与 14 维特征/风险因素返回。
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.api.v1.endpoints import predictions as predictions_endpoint
from app.models.commit import Commit
from app.models.feature_vector import FeatureSet, FeatureVector
from app.models.model_run import ModelRun
from app.models.prediction import Prediction, RiskLevel
from app.models.repository import Repository
from app.repositories import RepositoryRepo

URL = "https://github.com/apache/activemq"


def _seed(
    session: Session,
    *,
    active: bool = True,
    predictions: int = 3,
) -> tuple[Repository, ModelRun]:
    """造一个仓库 + 模型 + 若干提交/预测。"""
    repository = RepositoryRepo(session).upsert(URL)
    model = ModelRun(
        name="rf-run",
        model_type="random_forest",
        feature_set=FeatureSet.KAMEI14.value,
        auc=0.88,
        is_active=active,
    )
    session.add(model)
    session.flush()

    base_time = datetime(2026, 9, 18, 10, 24)
    probabilities = [0.92, 0.45, 0.15][:predictions]
    for index, probability in enumerate(probabilities):
        commit = Commit(
            repository_id=repository.id,
            commit_hash=f"{index + 1:040x}",
            author=f"dev{index}",
            committed_at=base_time + timedelta(days=index),
            lines_added=10,
            lines_deleted=2,
            files_changed=3,
        )
        session.add(commit)
        session.flush()
        session.add(
            FeatureVector(
                commit_id=commit.id,
                f3_nf=3,
                f6_ld=46,
                f4_entropy=0.77,
                feature_set=FeatureSet.KAMEI14.value,
            )
        )
        session.add(
            Prediction(
                commit_id=commit.id,
                model_run_id=model.id,
                risk_probability=probability,
                risk_level=RiskLevel.HIGH.value if probability >= 0.5 else RiskLevel.LOW.value,
                top_factors=[
                    {
                        "feature": "NF 修改文件数",
                        "value": 3,
                        "contribution": 0.82,
                        "description": "修改文件数偏多，缺陷引入可能性上升",
                    }
                ]
                if index == 0
                else None,
            )
        )
    session.commit()
    return repository, model


def _list(client, repository_id: int, **params):
    return client.get(f"/api/v1/repositories/{repository_id}/predictions", params=params)


def test_list_default_orders_by_risk_desc(client, session: Session) -> None:
    repository, model = _seed(session)

    body = _list(client, repository.id).json()

    assert body["code"] == 0
    data = body["data"]
    assert data["total"] == 3
    assert data["model_run_id"] == model.id
    assert [item["risk_probability"] for item in data["items"]] == [0.92, 0.45, 0.15]
    first = data["items"][0]
    assert set(first) == {
        "commit_hash",
        "author",
        "committed_at",
        "risk_probability",
        "risk_level",
    }
    assert first["risk_level"] == "HIGH"


def test_list_sort_by_time_desc(client, session: Session) -> None:
    repository, _ = _seed(session)

    data = _list(client, repository.id, sort="time_desc").json()["data"]

    times = [item["committed_at"] for item in data["items"]]
    assert times == sorted(times, reverse=True)


def test_list_sort_by_effort_aware(client, session: Session) -> None:
    """按审查效率排序：概率最高但改动巨大的提交应排到后面。"""
    repository, _ = _seed(session)
    # 第 1 条提交概率 0.92，但改动 10000 行；另外两条改动很小。
    big_change = (
        session.query(FeatureVector)
        .join(Commit, Commit.id == FeatureVector.commit_id)
        .filter(Commit.commit_hash == f"{1:040x}")
        .one()
    )
    big_change.f5_la = 10000
    session.commit()

    data = _list(client, repository.id, sort="effort_aware").json()["data"]

    # 0.45/sqrt(47) ≈ 0.066 > 0.15/sqrt(47) ≈ 0.022 > 0.92/sqrt(10047) ≈ 0.009
    assert [item["risk_probability"] for item in data["items"]] == [0.45, 0.15, 0.92]


def test_list_rejects_unknown_sort(client, session: Session) -> None:
    repository, _ = _seed(session)

    response = _list(client, repository.id, sort="random")

    assert response.status_code == 422


def test_list_filter_by_risk_level(client, session: Session) -> None:
    repository, _ = _seed(session)

    data = _list(client, repository.id, risk_level="HIGH").json()["data"]

    assert data["total"] == 1
    assert all(item["risk_level"] == "HIGH" for item in data["items"])


def test_list_filter_no_match_returns_empty(client, session: Session) -> None:
    # 造一个只有单条 LOW 预测的仓库，筛 HIGH 应无匹配。
    low_repo, model = _seed(session, predictions=1)
    # _seed 用概率 0.92（HIGH），改为 0.1（LOW）以制造无匹配场景。
    prediction = session.query(Prediction).filter_by(model_run_id=model.id).one()
    prediction.risk_probability = 0.1
    prediction.risk_level = RiskLevel.LOW.value
    session.commit()

    data = _list(client, low_repo.id, risk_level="HIGH").json()["data"]

    assert data["total"] == 0
    assert data["items"] == []


def test_list_page_beyond_total_is_empty(client, session: Session) -> None:
    repository, _ = _seed(session)

    data = _list(client, repository.id, page=5, size=20).json()["data"]

    assert data["items"] == []
    assert data["total"] == 3


def test_list_shows_latest_prediction_even_if_model_inactive(client, session: Session) -> None:
    """最近一次预测所用的模型即使未生效，列表也照常展示它（跟随用户选择）。"""
    repository, model = _seed(session, active=False)

    response = _list(client, repository.id)

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["model_run_id"] == model.id
    assert data["total"] == 3


def test_list_not_ready_without_predictions(client, session: Session) -> None:
    repository, _ = _seed(session, predictions=0)

    response = _list(client, repository.id)

    assert response.status_code == 409
    assert response.json()["code"] == "PREDICTION_NOT_READY"


def test_list_rejects_invalid_sort(client, session: Session) -> None:
    repository, _ = _seed(session)

    response = _list(client, repository.id, sort="bogus")

    assert response.status_code == 422


def test_commit_detail_returns_features_and_factors(client, session: Session) -> None:
    _seed(session)

    body = client.get("/api/v1/commits/" + f"{1:040x}").json()

    assert body["code"] == 0
    data = body["data"]
    assert data["commit_hash"] == f"{1:040x}"
    assert data["risk_probability"] == pytest.approx(0.92)
    assert data["risk_level"] == "HIGH"
    # 14 维特征全量返回
    assert data["features"]["f3_nf"] == 3
    assert data["features"]["f6_ld"] == 46
    assert data["features"]["f4_entropy"] == pytest.approx(0.77)
    assert len(data["features"]) == 14
    # 风险因素
    assert data["top_factors"][0]["feature"] == "NF 修改文件数"
    assert data["top_factors"][0]["contribution"] == pytest.approx(0.82)


def test_commit_detail_not_found(client, session: Session) -> None:
    _seed(session)

    response = client.get("/api/v1/commits/" + "f" * 40)

    assert response.status_code == 404
    assert response.json()["code"] == "COMMIT_NOT_FOUND"


def test_commit_detail_not_ready_without_prediction(client, session: Session) -> None:
    repository = RepositoryRepo(session).upsert(URL)
    session.add(
        Commit(
            repository_id=repository.id,
            commit_hash="a" * 40,
            committed_at=datetime(2026, 9, 18, 10, 0),
        )
    )
    session.commit()

    response = client.get("/api/v1/commits/" + "a" * 40)

    assert response.status_code == 409
    assert response.json()["code"] == "PREDICTION_NOT_READY"


# ------------------------------------------------- C3：XAI 方法切换与按需归因


def _save_artifact(directory, model_run_id: int) -> None:
    """训练并落一个 14 维逻辑回归产物，供详情页的按需归因使用。"""
    numpy = pytest.importorskip("numpy")
    pytest.importorskip("sklearn")
    from app.offline.artifact import save_model
    from app.offline.classic_models import CLASSIC_MODELS

    rng = numpy.random.default_rng(20261109)
    features = rng.normal(size=(80, 14))
    labels = (features[:, 0] + features[:, 2] > 0).astype(int).tolist()
    model = CLASSIC_MODELS["logistic"]()
    model.fit(features.tolist(), labels)
    save_model(model, directory / f"{model_run_id}.pkl")


def _detail(client, commit_hash: str, **params):
    return client.get(f"/api/v1/commits/{commit_hash}", params=params)


def test_commit_detail_lime_returns_same_structure_as_shap(
    client, session: Session, tmp_path, monkeypatch
) -> None:
    """C3：两种 XAI 方法都能出结果，且返回结构逐字段一致。

    `_seed` 造的模型与特征向量都是 kamei14（无语义向量），因此本用例同时验证：
    纯 14 维特征集不再因「语义向量为空」而跳过归因。
    """
    repository, model = _seed(session)
    _save_artifact(tmp_path, model.id)
    monkeypatch.setattr(predictions_endpoint, "DEFAULT_MODELS_DIR", tmp_path)

    commit_hash = f"{2:040x}"
    shap_body = _detail(client, commit_hash, method="shap").json()
    lime_body = _detail(client, commit_hash, method="lime").json()

    assert shap_body["code"] == lime_body["code"] == 0
    shap_factors = shap_body["data"]["top_factors"]
    lime_factors = lime_body["data"]["top_factors"]
    assert shap_factors and lime_factors
    assert set(shap_factors[0]) == set(lime_factors[0])


def test_commit_detail_rejects_unknown_xai_method(client, session: Session) -> None:
    """非法方法名由参数校验拦下（422），而不是悄悄退回默认实现。"""
    _seed(session)

    response = _detail(client, f"{1:040x}", method="anchor")

    assert response.status_code == 422


def test_commit_detail_attribution_failure_keeps_detail(
    client, session: Session, tmp_path, monkeypatch
) -> None:
    """归因失败只降级为空列表，详情本身仍正常返回（不再静默，但也不报错）。"""
    _seed(session)
    monkeypatch.setattr(predictions_endpoint, "DEFAULT_MODELS_DIR", tmp_path)

    response = _detail(client, f"{2:040x}", method="lime")

    assert response.status_code == 200
    assert response.json()["data"]["top_factors"] == []


def test_attributions_cache_keeps_both_methods(
    client, session: Session, tmp_path, monkeypatch
) -> None:
    """两种方法的归因分别缓存，互不覆盖；top_factors 始终镜像 SHAP。"""
    repository, model = _seed(session)
    _save_artifact(tmp_path, model.id)
    monkeypatch.setattr(predictions_endpoint, "DEFAULT_MODELS_DIR", tmp_path)

    commit_hash = f"{2:040x}"
    shap_factors = _detail(client, commit_hash, method="shap").json()["data"]["top_factors"]
    lime_factors = _detail(client, commit_hash, method="lime").json()["data"]["top_factors"]

    session.expire_all()
    commit = session.query(Commit).filter_by(commit_hash=commit_hash).one()
    prediction = session.query(Prediction).filter_by(commit_id=commit.id).one()

    assert set(prediction.attributions or {}) == {"shap", "lime"}
    assert prediction.attributions["shap"] == shap_factors
    assert prediction.attributions["lime"] == lime_factors
    assert prediction.top_factors == shap_factors


def test_legacy_semantic_cached_factors_are_recomputed(
    client, session: Session, tmp_path, monkeypatch
) -> None:
    """旧缓存含逐维语义列名时判定为过期，重算并按合并口径覆盖。"""
    repository, model = _seed(session)
    _save_artifact(tmp_path, model.id)
    monkeypatch.setattr(predictions_endpoint, "DEFAULT_MODELS_DIR", tmp_path)

    commit = session.query(Commit).filter_by(commit_hash=f"{1:040x}").one()
    prediction = session.query(Prediction).filter_by(commit_id=commit.id).one()
    prediction.top_factors = [
        {"feature": "s583", "value": 0.1, "contribution": 0.4, "description": "旧口径"}
    ]
    session.commit()

    factors = _detail(client, f"{1:040x}").json()["data"]["top_factors"]

    assert all(not str(item["feature"]).startswith("s5") for item in factors)


def test_commit_detail_defaults_to_shap(client, session: Session) -> None:
    """不带 method 时按 SHAP 返回，与显式 method=shap 一致。"""
    _seed(session)

    default_body = _detail(client, f"{1:040x}").json()
    explicit_body = _detail(client, f"{1:040x}", method="shap").json()

    assert default_body["data"]["top_factors"] == explicit_body["data"]["top_factors"]
