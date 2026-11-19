"""风险清单 CSV 导出测试（任务 7.11）。

规格要求：导出内容的行集与风险列表在当前筛选条件下一致；筛选为空时返回表头完整的
空 CSV 或明确提示，不报错。另覆盖「导出不分页」「仓库不存在」「无生效模型」三类边界。
"""

from __future__ import annotations

import csv
import io
from datetime import datetime

from openpyxl import load_workbook
from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.model_run import ModelRun
from app.models.prediction import Prediction
from app.models.repository import Repository
from app.repositories import CommitRepo, RepositoryRepo

URL = "https://github.com/apache/activemq"

HEADER = ["commit_hash", "author", "committed_at", "risk_probability", "risk_level"]


def _seed(
    session: Session,
    rows: list[tuple[str, float, int]],
    *,
    active: bool = True,
) -> Repository:
    """造一个仓库 + 一个模型 + 若干 (风险等级, 概率, 提交日) 的预测。"""
    repository = RepositoryRepo(session).upsert(URL)
    session.commit()

    model = ModelRun(name="logistic", model_type="logistic", auc=0.8, is_active=active)
    session.add(model)
    session.commit()

    commit_repo = CommitRepo(session)
    for index, (level, probability, day) in enumerate(rows, start=1):
        commit = commit_repo.upsert(
            Commit(
                repository_id=repository.id,
                commit_hash=f"{index:040d}",
                author=f"dev{index}",
                committed_at=datetime(2026, 1, day),
            )
        )
        session.add(
            Prediction(
                commit_id=commit.id,
                model_run_id=model.id,
                risk_probability=probability,
                risk_level=level,
            )
        )
    session.commit()
    return repository


def _parse_csv(text: str) -> list[list[str]]:
    return list(csv.reader(io.StringIO(text)))


def test_export_returns_header_and_rows(client, session: Session) -> None:
    repository = _seed(session, [("LOW", 0.2, 1), ("HIGH", 0.9, 2)])

    response = client.get(f"/api/v1/repositories/{repository.id}/predictions/export")

    assert response.status_code == 200
    rows = _parse_csv(response.text)
    assert rows[0] == HEADER
    # 默认按概率降序：0.9 在前
    assert [row[4] for row in rows[1:]] == ["HIGH", "LOW"]
    assert rows[1][0] == "0000000000000000000000000000000000000002"
    assert rows[1][1] == "dev2"
    assert rows[1][2] == "2026-01-02T00:00:00"
    assert rows[1][3] == "0.900000"


def test_export_returns_xlsx(client, session: Session) -> None:
    repository = _seed(session, [("HIGH", 0.9, 2)])

    response = client.get(
        f"/api/v1/repositories/{repository.id}/predictions/export",
        params={"format": "xlsx"},
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    workbook = load_workbook(io.BytesIO(response.content), read_only=True)
    rows = list(workbook.active.iter_rows(values_only=True))
    assert list(rows[0]) == HEADER
    assert rows[1][4] == "HIGH"


def test_export_applies_risk_level_filter(client, session: Session) -> None:
    repository = _seed(session, [("HIGH", 0.9, 1), ("LOW", 0.2, 2), ("HIGH", 0.8, 3)])

    response = client.get(
        f"/api/v1/repositories/{repository.id}/predictions/export",
        params={"risk_level": "HIGH"},
    )

    rows = _parse_csv(response.text)
    assert len(rows) == 3  # 表头 + 2 条 HIGH
    assert all(row[4] == "HIGH" for row in rows[1:])
    assert response.headers["X-Risk-Count"] == "2"


def test_export_sorts_by_commit_time_when_requested(client, session: Session) -> None:
    repository = _seed(session, [("LOW", 0.9, 1), ("HIGH", 0.2, 3)])

    response = client.get(
        f"/api/v1/repositories/{repository.id}/predictions/export",
        params={"sort": "time_desc"},
    )

    rows = _parse_csv(response.text)
    assert [row[2] for row in rows[1:]] == ["2026-01-03T00:00:00", "2026-01-01T00:00:00"]


def test_export_empty_filter_returns_header_only(client, session: Session) -> None:
    """筛选没有匹配行时仍返回 200 + 完整表头，不报错。"""
    repository = _seed(session, [("LOW", 0.2, 1)])

    response = client.get(
        f"/api/v1/repositories/{repository.id}/predictions/export",
        params={"risk_level": "HIGH"},
    )

    assert response.status_code == 200
    assert _parse_csv(response.text) == [HEADER]
    assert response.headers["X-Risk-Count"] == "0"


def test_export_is_not_truncated_by_page_size(client, session: Session) -> None:
    """导出不分页：超过列表默认页大小（20）也必须全部给出。"""
    repository = _seed(session, [("HIGH", 0.5, 1)] * 120)

    response = client.get(f"/api/v1/repositories/{repository.id}/predictions/export")

    assert len(_parse_csv(response.text)) == 121  # 表头 + 120 行
    assert response.headers["X-Risk-Count"] == "120"


def test_export_content_type_and_filename(client, session: Session) -> None:
    repository = _seed(session, [("HIGH", 0.5, 1)])

    response = client.get(f"/api/v1/repositories/{repository.id}/predictions/export")

    assert response.headers["content-type"].startswith("text/csv")
    assert "risk_commits_activemq.csv" in response.headers["content-disposition"]


def test_export_unknown_repository_returns_not_found(client) -> None:
    response = client.get("/api/v1/repositories/9999/predictions/export")

    assert response.status_code == 404
    assert response.json()["code"] == "REPOSITORY_NOT_FOUND"


def test_export_uses_latest_prediction_model(client, session: Session) -> None:
    """模型即使未生效，只要是最近一次预测，导出也照常可用。"""
    repository = _seed(session, [("HIGH", 0.5, 1)], active=False)

    response = client.get(f"/api/v1/repositories/{repository.id}/predictions/export")

    assert response.status_code == 200
    assert response.headers["X-Model-Scope"] == "global"
