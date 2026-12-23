"""样本集导出测试（任务 4.10 / 7.9）。

覆盖 spec 中 5 个 Scenario：正常导出、特征集非法、特征未就绪、仓库不存在、
无可用样本；并校验 CSV 列序契约。
"""

from __future__ import annotations

import csv
import io
from datetime import datetime

import pytest
from sqlalchemy.orm import Session

from app.models.commit import Commit
from app.models.feature_vector import FEATURE_NAMES, FeatureSet, FeatureVector
from app.models.repository import Repository
from app.services.sample_export import (
    FEATURE_SET_COLUMN,
    META_COLUMNS,
    FeatureNotReadyError,
    InvalidFeatureSetError,
    build_header,
    export_samples,
    parse_feature_set,
)


def _repository(session: Session, slug: str = "activemq") -> Repository:
    repository = Repository(url=f"https://github.com/apache/{slug}.git")
    session.add(repository)
    session.flush()
    return repository


def _commit(
    session: Session,
    repository: Repository,
    commit_hash: str,
    *,
    committed_at: datetime | None = None,
    is_defect: bool | None = True,
    defect_type: str | None = "logic",
    author: str | None = "alice",
) -> Commit:
    commit = Commit(
        repository_id=repository.id,
        commit_hash=commit_hash,
        author=author,
        committed_at=committed_at or datetime(2026, 1, 1, 12, 0, 0),
        is_defect_introducing=is_defect,
        defect_type=defect_type,
    )
    session.add(commit)
    session.flush()
    return commit


def _feature(
    session: Session,
    commit: Commit,
    *,
    feature_set: FeatureSet = FeatureSet.KAMEI14,
    semantic_vector: list[float] | None = None,
    ns: int = 2,
) -> FeatureVector:
    vector = FeatureVector(
        commit_id=commit.id,
        feature_set=feature_set.value,
        semantic_vector=semantic_vector,
        f1_ns=ns,
        f4_entropy=0.5,
        f10_age=3.141592653589793,
    )
    session.add(vector)
    session.flush()
    return vector


def _parse(content: str) -> list[list[str]]:
    return list(csv.reader(io.StringIO(content)))


# ---------------------------------------------------------------- 服务层


def test_parse_feature_set_accepts_both_values() -> None:
    assert parse_feature_set("kamei14") is FeatureSet.KAMEI14
    assert parse_feature_set("semantic") is FeatureSet.SEMANTIC
    assert parse_feature_set("kamei14+semantic") is FeatureSet.KAMEI14_SEMANTIC


def test_parse_feature_set_rejects_unknown() -> None:
    with pytest.raises(InvalidFeatureSetError):
        parse_feature_set("kamei15")


def test_build_header_column_order_is_a_contract() -> None:
    header = build_header(FeatureSet.KAMEI14)

    assert header[: len(META_COLUMNS)] == list(META_COLUMNS)
    assert header[len(META_COLUMNS) : -1] == list(FEATURE_NAMES)
    assert header[-1] == FEATURE_SET_COLUMN


def test_build_header_appends_semantic_columns() -> None:
    header = build_header(FeatureSet.KAMEI14_SEMANTIC, semantic_dim=3)

    assert header[-4:] == ["s0", "s1", "s2", FEATURE_SET_COLUMN]


def test_build_header_semantic_only_has_no_expert_columns() -> None:
    header = build_header(FeatureSet.SEMANTIC, semantic_dim=2)

    assert header[: len(META_COLUMNS)] == list(META_COLUMNS)
    assert header[len(META_COLUMNS) : -1] == ["s0", "s1"]
    assert header[-1] == FEATURE_SET_COLUMN


def test_export_kamei14_content_matches_feature_set(session: Session) -> None:
    repository = _repository(session)
    commit = _commit(session, repository, "a" * 40)
    _feature(session, commit)

    result = export_samples(session, repository, FeatureSet.KAMEI14)
    rows = _parse(result.content)

    assert result.row_count == 1
    assert rows[0] == build_header(FeatureSet.KAMEI14)
    record = dict(zip(rows[0], rows[1], strict=True))
    assert record["commit_hash"] == "a" * 40
    assert record["author"] == "alice"
    assert record["committed_at"] == "2026-01-01T12:00:00"
    assert record["is_defect_introducing"] == "1"
    assert record["defect_type"] == "logic"
    assert record["f1_ns"] == "2"
    assert record["feature_set"] == "kamei14"
    # 浮点按 6 位小数落盘，避免二进制浮点噪声
    assert record["f10_age"] == "3.141593"


def test_export_feature_set_views(session: Session) -> None:
    """专家视图包含语义样本（它们同样有 14 维）；语义视图只含真有向量的样本。"""
    repository = _repository(session)
    only_kamei = _commit(session, repository, "b" * 40)
    _feature(session, only_kamei)
    both = _commit(session, repository, "c" * 40)
    _feature(session, both, feature_set=FeatureSet.KAMEI14_SEMANTIC, semantic_vector=[0.1, 0.2])

    kamei_rows = _parse(export_samples(session, repository, FeatureSet.KAMEI14).content)
    semantic_rows = _parse(export_samples(session, repository, FeatureSet.KAMEI14_SEMANTIC).content)

    assert [row[0] for row in kamei_rows[1:]] == ["b" * 40, "c" * 40]
    assert [row[0] for row in semantic_rows[1:]] == ["c" * 40]


def test_export_semantic_appends_vector_columns(session: Session) -> None:
    repository = _repository(session)
    commit = _commit(session, repository, "d" * 40)
    _feature(
        session,
        commit,
        feature_set=FeatureSet.SEMANTIC,
        semantic_vector=[0.125, -0.5],
    )

    rows = _parse(export_samples(session, repository, FeatureSet.SEMANTIC).content)

    assert rows[0][-3:] == ["s0", "s1", FEATURE_SET_COLUMN]
    assert rows[1][-3:] == ["0.125000", "-0.500000", "semantic"]
    assert len(rows[0]) == len(META_COLUMNS) + 2 + 1


def test_export_combined_keeps_expert_and_semantic_columns(session: Session) -> None:
    repository = _repository(session)
    commit = _commit(session, repository, "d1" * 20)
    _feature(
        session,
        commit,
        feature_set=FeatureSet.KAMEI14_SEMANTIC,
        semantic_vector=[0.25, 0.75],
    )

    rows = _parse(export_samples(session, repository, FeatureSet.KAMEI14_SEMANTIC).content)

    header = rows[0]
    record = dict(zip(header, rows[1], strict=True))
    assert "f1_ns" in header and "s0" in header and "s1" in header
    assert header[-3:] == ["s0", "s1", FEATURE_SET_COLUMN]
    assert record["f1_ns"] == "2"
    assert record["s0"] == "0.250000"
    assert record["feature_set"] == "kamei14+semantic"


def test_export_semantic_pads_missing_dimension(session: Session) -> None:
    repository = _repository(session)
    full = _commit(session, repository, "e" * 40)
    _feature(
        session,
        full,
        feature_set=FeatureSet.SEMANTIC,
        semantic_vector=[0.1, 0.2, 0.3],
    )
    shorter = _commit(session, repository, "f" * 40)
    _feature(session, shorter, feature_set=FeatureSet.SEMANTIC, semantic_vector=[0.9])

    rows = _parse(export_samples(session, repository, FeatureSet.SEMANTIC).content)

    assert len(rows[0]) == len(rows[1]) == len(rows[2])
    assert rows[2][-4:] == ["0.900000", "", "", "semantic"]


def test_export_orders_rows_by_commit_time(session: Session) -> None:
    repository = _repository(session)
    later = _commit(session, repository, "2" * 40, committed_at=datetime(2026, 3, 1))
    _feature(session, later)
    earlier = _commit(session, repository, "1" * 40, committed_at=datetime(2026, 2, 1))
    _feature(session, earlier)

    rows = _parse(export_samples(session, repository, FeatureSet.KAMEI14).content)

    assert [row[0] for row in rows[1:]] == ["1" * 40, "2" * 40]


def test_export_unlabelled_commit_leaves_label_blank(session: Session) -> None:
    repository = _repository(session)
    commit = _commit(session, repository, "9" * 40, is_defect=None, defect_type=None)
    _feature(session, commit)

    rows = _parse(export_samples(session, repository, FeatureSet.KAMEI14).content)

    record = dict(zip(rows[0], rows[1], strict=True))
    assert record["is_defect_introducing"] == ""
    assert record["defect_type"] == ""


def test_export_empty_repository_returns_header_only(session: Session) -> None:
    repository = _repository(session)

    result = export_samples(session, repository, FeatureSet.KAMEI14)
    rows = _parse(result.content)

    assert result.row_count == 0
    assert rows == [build_header(FeatureSet.KAMEI14)]


def test_export_feature_not_ready_when_commits_lack_features(session: Session) -> None:
    repository = _repository(session)
    _commit(session, repository, "7" * 40)

    with pytest.raises(FeatureNotReadyError):
        export_samples(session, repository, FeatureSet.KAMEI14)


# ---------------------------------------------------------------- 接口层


def test_api_export_returns_csv_stream(client, session: Session) -> None:
    repository = _repository(session, slug="lucene-core")
    commit = _commit(session, repository, "a" * 40)
    _feature(session, commit)
    session.commit()

    response = client.get(
        f"/api/v1/repositories/{repository.id}/samples/export",
        params={"feature_set": "kamei14"},
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    assert "lucene-core_kamei14" in response.headers["content-disposition"]
    assert response.headers["x-sample-count"] == "1"
    rows = _parse(response.text)
    assert rows[0] == build_header(FeatureSet.KAMEI14)
    assert rows[1][0] == "a" * 40


def test_api_export_defaults_to_kamei14(client, session: Session) -> None:
    repository = _repository(session)
    commit = _commit(session, repository, "a" * 40)
    _feature(session, commit)
    session.commit()

    response = client.get(f"/api/v1/repositories/{repository.id}/samples/export")

    assert response.status_code == 200
    assert response.headers["x-sample-count"] == "1"


def test_api_export_invalid_feature_set(client, session: Session) -> None:
    repository = _repository(session)
    session.commit()

    response = client.get(
        f"/api/v1/repositories/{repository.id}/samples/export",
        params={"feature_set": "kamei99"},
    )

    assert response.status_code == 400
    assert response.json()["code"] == "INVALID_FEATURE_SET"


def test_api_export_repository_not_found(client) -> None:
    response = client.get(
        "/api/v1/repositories/9999/samples/export",
        params={"feature_set": "kamei14"},
    )

    assert response.status_code == 404
    assert response.json()["code"] == "REPOSITORY_NOT_FOUND"


def test_api_export_feature_not_ready(client, session: Session) -> None:
    repository = _repository(session)
    _commit(session, repository, "a" * 40)
    session.commit()

    response = client.get(
        f"/api/v1/repositories/{repository.id}/samples/export",
        params={"feature_set": "kamei14"},
    )

    assert response.status_code == 409
    assert response.json()["code"] == "FEATURE_NOT_READY"


def test_api_export_empty_sample_set_returns_header(client, session: Session) -> None:
    repository = _repository(session)
    session.commit()

    response = client.get(
        f"/api/v1/repositories/{repository.id}/samples/export",
        params={"feature_set": "kamei14"},
    )

    assert response.status_code == 200
    assert response.headers["x-sample-count"] == "0"
    assert _parse(response.text) == [build_header(FeatureSet.KAMEI14)]
