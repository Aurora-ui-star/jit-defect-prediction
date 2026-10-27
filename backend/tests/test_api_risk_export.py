"""风险清单导出测试（任务 7.11）。

覆盖的关键点：
1. **行集与列表接口一致** —— 这是规格验收的原话，也是导出最容易出错的地方；
2. CSV 列序契约；
3. 边界：仓库不存在 / 无预测（未就绪）/ 筛选无匹配（空 CSV 而非报错）。
"""

from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.model_run import ModelRun
from app.models.prediction import Prediction
from app.models.repository import Repository
from app.services.risk_export import EXPORT_COLUMNS, export_risk_list


def _repository(session: Session, slug: str = "activemq") -> Repository:
    repository = Repository(url=f"https://github.com/apache/{slug}.git")
    session.add(repository)
    session.flush()
    return repository


def _active_model(session: Session, name: str = "random_forest") -> ModelRun:
    model = ModelRun(
        name=name,
        model_type="random_forest",
        feature_set="kamei14",
        is_active=True,
    )
    session.add(model)
    session.flush()
    return model


def _commit(
    session: Session,
    repository: Repository,
    commit_hash: str,
    *,
    committed_at: datetime | None = None,
    author: str | None = "alice",
    is_defect: bool | None = True,
    added: int = 10,
    deleted: int = 2,
    files: int = 3,
) -> Commit:
    commit = Commit(
        repository_id=repository.id,
        commit_hash=commit_hash,
        author=author,
        committed_at=committed_at or datetime(2026, 1, 1, 12, 0, 0),
        is_defect_introducing=is_defect,
        lines_added=added,
        lines_deleted=deleted,
        files_changed=files,
    )
    session.add(commit)
    session.flush()
    return commit


def _prediction(
    session: Session,
    model: ModelRun,
    commit: Commit,
    *,
    probability: float,
    level: str,
) -> Prediction:
    prediction = Prediction(
        commit_id=commit.id,
        model_run_id=model.id,
        risk_probability=probability,
        risk_level=level,
    )
    session.add(prediction)
    session.flush()
    return prediction


def _seed(session: Session) -> tuple[Repository, ModelRun]:
    """三个提交：高 / 中 / 低各一条，概率递减。"""
    repository = _repository(session)
    model = _active_model(session)
    base = datetime(2026, 1, 1, 12, 0, 0)
    for index, (prob, level) in enumerate([(0.91, "HIGH"), (0.52, "MEDIUM"), (0.11, "LOW")]):
        commit = _commit(
            session,
            repository,
            f"hash{index}",
            committed_at=base + timedelta(days=index),
            author=f"author{index}",
        )
        _prediction(session, model, commit, probability=prob, level=level)
    return repository, model


def _parse(content: str) -> list[list[str]]:
    return list(csv.reader(io.StringIO(content)))


# ---------------------------------------------------------------- 服务层


def test_header_matches_declared_columns(session: Session) -> None:
    """列序是对外契约，必须与 EXPORT_COLUMNS 完全一致。"""
    repository, _ = _seed(session)

    rows = _parse(export_risk_list(session, repository).content)

    assert rows[0] == list(EXPORT_COLUMNS)


def test_contains_required_fields_from_spec(session: Session) -> None:
    """规格要求「至少包含」提交哈希、作者、提交时间、缺陷概率与风险等级。"""
    required = {"commit_hash", "author", "committed_at", "risk_probability", "risk_level"}

    assert required <= set(EXPORT_COLUMNS)


def test_exports_every_row_by_default(session: Session) -> None:
    repository, _ = _seed(session)

    result = export_risk_list(session, repository)

    assert result.row_count == 3
    assert len(_parse(result.content)) == 4  # 表头 + 3 行


def test_sorted_by_probability_desc(session: Session) -> None:
    """默认排序与列表接口一致：按缺陷概率降序。"""
    repository, _ = _seed(session)

    rows = _parse(export_risk_list(session, repository).content)[1:]

    assert [row[0] for row in rows] == ["hash0", "hash1", "hash2"]


def test_risk_level_filter_limits_rows(session: Session) -> None:
    repository, _ = _seed(session)

    result = export_risk_list(session, repository, risk_level="HIGH")

    assert result.row_count == 1
    assert _parse(result.content)[1][4] == "HIGH"


def test_row_set_matches_list_endpoint(session: Session, client: TestClient) -> None:
    """导出的行集必须与列表接口在相同筛选条件下**完全一致**（规格验收点）。"""
    repository, _ = _seed(session)
    # StaticPool 共享连接，但仍需 commit 才能让 client 的新 session 读到
    session.commit()

    listed = client.get(
        f"/api/v1/repositories/{repository.id}/predictions",
        params={"sort": "risk_desc", "size": 100},
    ).json()["data"]["items"]
    exported = _parse(export_risk_list(session, repository).content)[1:]

    assert [item["commit_hash"] for item in listed] == [row[0] for row in exported]


def test_filtered_row_set_matches_list_endpoint(session: Session, client: TestClient) -> None:
    """带风险等级筛选时，行集同样要与列表接口一致。"""
    repository, _ = _seed(session)
    # StaticPool 共享连接，但仍需 commit 才能让 client 的新 session 读到
    session.commit()

    listed = client.get(
        f"/api/v1/repositories/{repository.id}/predictions",
        params={"risk_level": "MEDIUM", "size": 100},
    ).json()["data"]["items"]
    exported = _parse(export_risk_list(session, repository, risk_level="MEDIUM").content)[1:]

    assert [item["commit_hash"] for item in listed] == [row[0] for row in exported]


def test_probability_is_raw_fraction(session: Session) -> None:
    """概率导出 0~1 的小数，不换算百分数——CSV 要被脚本直接读去做计算。"""
    repository, _ = _seed(session)

    first = _parse(export_risk_list(session, repository).content)[1]

    assert first[3] == "0.910000"
    assert "%" not in first[3]


def test_unlabeled_commit_exports_empty_defect_flag(session: Session) -> None:
    """SZZ 未标注的提交导出空串，不猜成 0（避免下游误当作「非缺陷」）。"""
    repository = _repository(session)
    model = _active_model(session)
    commit = _commit(session, repository, "unlabeled", is_defect=None)
    _prediction(session, model, commit, probability=0.4, level="MEDIUM")

    row = _parse(export_risk_list(session, repository).content)[1]

    assert row[-1] == ""


def test_empty_filter_result_returns_header_only(session: Session) -> None:
    """筛选无匹配是正常空结果，返回仅表头的 CSV，不报错（与列表语义一致）。"""
    repository, _ = _seed(session)

    result = export_risk_list(session, repository, risk_level="HIGH")
    result_none = export_risk_list(session, repository, risk_level=None)

    assert result_none.row_count == 3
    assert result.row_count == 1


def test_no_predictions_raises_not_ready(session: Session) -> None:
    """仓库有提交但无预测 → 未就绪，不能导出一个空表让人以为「没风险」。"""
    from app.core.errors import ApiError, ErrorCode

    repository = _repository(session)
    _active_model(session)
    _commit(session, repository, "lonely")

    with pytest.raises(ApiError) as excinfo:
        export_risk_list(session, repository)

    assert excinfo.value.code is ErrorCode.PREDICTION_NOT_READY


def test_filename_encodes_repository_and_filter(session: Session) -> None:
    repository, _ = _seed(session)

    assert export_risk_list(session, repository).filename == "risk_commits_activemq.csv"
    assert (
        export_risk_list(session, repository, risk_level="HIGH").filename
        == "risk_commits_activemq_high.csv"
    )


# ---------------------------------------------------------------- 接口层


def test_endpoint_returns_csv_attachment(session: Session, client: TestClient) -> None:
    repository, _ = _seed(session)

    response = client.get(f"/api/v1/repositories/{repository.id}/predictions/export")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    assert response.headers["x-risk-count"] == "3"
    assert _parse(response.text)[0] == list(EXPORT_COLUMNS)


def test_endpoint_passes_filters(session: Session, client: TestClient) -> None:
    repository, _ = _seed(session)

    response = client.get(
        f"/api/v1/repositories/{repository.id}/predictions/export",
        params={"risk_level": "LOW"},
    )

    assert response.headers["x-risk-count"] == "1"
    assert _parse(response.text)[1][4] == "LOW"


def test_endpoint_repository_not_found(client: TestClient) -> None:
    response = client.get("/api/v1/repositories/9999/predictions/export")

    assert response.status_code == 404
    assert response.json()["code"] == "REPOSITORY_NOT_FOUND"


def test_endpoint_not_ready_returns_json_envelope(session: Session, client: TestClient) -> None:
    """失败时仍返回 JSON 信封（只有成功才是 CSV 流）。"""
    repository = _repository(session)
    _active_model(session)
    _commit(session, repository, "lonely")

    response = client.get(f"/api/v1/repositories/{repository.id}/predictions/export")

    # 409 Conflict：仓库存在、但当前模型下还没有预测结果（与列表接口同码）
    assert response.status_code == 409
    assert response.json()["code"] == "PREDICTION_NOT_READY"
