"""仓库接入服务层测试（任务 3.1 / 3.2 / 3.4）。"""

from __future__ import annotations

import pytest
from sqlalchemy.orm import Session

from app.core.errors import ApiError, ErrorCode
from app.models.repository import TaskStatus
from app.repositories import RepositoryRepo
from app.services.repository import (
    register_repository,
    validate_max_commits,
    validate_url,
)

URL = "https://github.com/apache/activemq"


def test_validate_url_accepts_https_and_normalizes() -> None:
    assert validate_url("  https://github.com/apache/activemq  ") == URL
    assert validate_url("http://github.com/repo.git") == "http://github.com/repo.git"


def test_validate_url_rejects_non_github_host() -> None:
    """只接受 GitHub，GitLab 等主机名按 INVALID_URL 拒绝（BUG-012）。"""
    with pytest.raises(ApiError) as excinfo:
        validate_url("https://gitlab.com/group/project")
    assert excinfo.value.code == ErrorCode.INVALID_URL


@pytest.mark.parametrize(
    "bad_url",
    ["", "github.com/apache/activemq", "ftp://example.com/x", "https://", "https://a b.com/x"],
)
def test_validate_url_rejects_invalid(bad_url: str) -> None:
    with pytest.raises(ApiError) as exc:
        validate_url(bad_url)
    assert exc.value.code == ErrorCode.INVALID_URL


def test_validate_url_rejects_too_long() -> None:
    with pytest.raises(ApiError) as exc:
        validate_url("https://example.com/" + "a" * 300)
    assert exc.value.code == ErrorCode.INVALID_URL


def test_validate_max_commits_uses_default_when_none() -> None:
    assert validate_max_commits(None) == 2000


def test_validate_max_commits_accepts_bounds() -> None:
    assert validate_max_commits(100) == 100
    assert validate_max_commits(10000) == 10000


@pytest.mark.parametrize("value", [99, 10001, 0, -1])
def test_validate_max_commits_out_of_range(value: int) -> None:
    with pytest.raises(ApiError) as exc:
        validate_max_commits(value)
    assert exc.value.code == ErrorCode.MAX_COMMITS_OUT_OF_RANGE


def test_register_repository_creates_and_queues(session: Session) -> None:
    result = register_repository(session, URL, max_commits=500)

    assert result.reused is False
    assert result.repository.status == TaskStatus.QUEUED.value
    assert result.repository.max_commits == 500
    assert RepositoryRepo(session).count() == 1


def test_register_repository_reuses_existing_row_by_url(session: Session) -> None:
    first = register_repository(session, URL)
    second = register_repository(session, URL, max_commits=800)

    assert second.reused is True
    assert second.repository.id == first.repository.id
    assert RepositoryRepo(session).count() == 1
    assert second.repository.max_commits == 800
    assert second.repository.status == TaskStatus.QUEUED.value


def test_register_repository_rejects_when_running(session: Session) -> None:
    RepositoryRepo(session).upsert(URL, status=TaskStatus.RUNNING.value)
    session.commit()

    with pytest.raises(ApiError) as exc:
        register_repository(session, URL)
    assert exc.value.code == ErrorCode.REPO_ALREADY_ANALYZING


def test_register_repository_invalid_url_before_db(session: Session) -> None:
    with pytest.raises(ApiError) as exc:
        register_repository(session, "not-a-url")
    assert exc.value.code == ErrorCode.INVALID_URL
    assert RepositoryRepo(session).count() == 0
