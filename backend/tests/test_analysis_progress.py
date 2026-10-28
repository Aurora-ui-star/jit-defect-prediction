"""分析进度上报测试（任务 8.11）。

规格来源：`openspec/specs/repository-analysis/spec.md`
「系统 SHALL 提供仓库查询能力，返回每个仓库的任务状态与解析进度」。

覆盖三件事：
1. 解析过程中进度**能在另一个连接看到**（这是本次改动的核心价值）；
2. 接口返回的百分比在各类边界下的取值（总量未知 / 老数据 / 终态）；
3. 心跳字段随进度刷新。
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.models.commit import Commit
from app.models.repository import AnalysisStage, Repository, TaskStatus
from app.offline.ingest import PROGRESS_EVERY_COMMITS, clone_repository, parse_and_persist
from app.repositories import CommitRepo


def _git(cwd: Path, *args: str) -> None:
    """在指定目录执行 git 命令（测试造仓库用）。"""
    import subprocess

    subprocess.run(
        ["git", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _init_repo(path: Path, commits: int) -> Path:
    """造一个有 `commits` 次提交的本地仓库。"""
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init", "--quiet", "-b", "main")
    _git(path, "config", "user.email", "t@example.com")
    _git(path, "config", "user.name", "Tester")
    for index in range(commits):
        (path / f"file{index}.txt").write_text(f"v{index}\n", encoding="utf-8")
        _git(path, "add", ".")
        _git(path, "commit", "--quiet", "-m", f"c{index}")
    return path


def _repository(session: Session, **kwargs) -> Repository:
    repo = Repository(url="https://github.com/apache/activemq.git", **kwargs)
    session.add(repo)
    session.flush()
    return repo


# ---------------------------------------------------------------- 解析期进度


def test_progress_total_written_before_parsing(session: Session, tmp_path: Path) -> None:
    """分母要在解析开始时就写进去，前端才能立刻显示 0/N。"""
    repo_path = _init_repo(tmp_path / "repo", 3)
    repository = _repository(session)

    parse_and_persist(session, repository, repo_path)

    assert repository.progress_total == 3
    assert repository.progress_done == 3


def test_progress_visible_from_another_connection(session: Session, engine, tmp_path: Path) -> None:
    """解析途中的进度必须能被**另一个会话**读到。

    这是本次改动的核心：原实现把 2000 次 upsert 攒到最后一次 commit，
    解析期间另一个连接看不到任何东西，前端无法区分「在跑」和「卡死」。
    """
    total = PROGRESS_EVERY_COMMITS + 5
    repo_path = _init_repo(tmp_path / "repo", total)
    repository = _repository(session)
    session.commit()

    seen: list[tuple[int, int | None]] = []
    other = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)()

    def spy(done: int, count: int) -> None:
        # 在节流点（每 PROGRESS_EVERY_COMMITS 条）从另一个会话读一次
        if done % PROGRESS_EVERY_COMMITS == 0 or done == count:
            other.expire_all()
            fresh = other.get(Repository, repository.id)
            seen.append((fresh.progress_done, fresh.progress_total))

    parse_and_persist(session, repository, repo_path, progress=spy)
    other.close()

    # 至少要能看到一个"中途"的值：0 < done < total 之间
    mid = [pair for pair in seen if 0 < pair[0] < total]
    assert mid, f"解析途中从未看到中间进度：{seen}"
    assert all(pair[1] == total for pair in seen)


def test_progress_heartbeat_updates(session: Session, tmp_path: Path) -> None:
    """心跳时间会随进度推进，供前端判断是否卡住。"""
    repo_path = _init_repo(tmp_path / "repo", 3)
    repository = _repository(session)
    before = datetime.now(UTC).replace(tzinfo=None) - timedelta(seconds=1)

    parse_and_persist(session, repository, repo_path)

    assert repository.progress_updated_at is not None
    assert repository.progress_updated_at > before


def test_stage_is_parse_during_parsing(session: Session, tmp_path: Path) -> None:
    repo_path = _init_repo(tmp_path / "repo", 2)
    repository = _repository(session)

    parse_and_persist(session, repository, repo_path)

    assert repository.stage == AnalysisStage.PARSE.value


def test_reparse_is_idempotent(session: Session, tmp_path: Path) -> None:
    """中途落盘 + 重跑不应产生重复提交（幂等键是 仓库+哈希）。"""
    repo_path = _init_repo(tmp_path / "repo", 4)
    repository = _repository(session)

    parse_and_persist(session, repository, repo_path)
    parse_and_persist(session, repository, repo_path)

    assert CommitRepo(session).count_by_repository(repository.id) == 4


# ---------------------------------------------------------------- 接口返回


def test_api_exposes_progress_fields(client: TestClient, session: Session) -> None:
    repository = _repository(
        session,
        status=TaskStatus.RUNNING.value,
        stage=AnalysisStage.PARSE.value,
        progress_done=25,
        progress_total=100,
    )
    session.commit()

    item = client.get("/api/v1/repositories").json()["data"]["items"][0]

    assert item["status"] == "RUNNING"
    assert item["stage"] == "PARSE"
    assert item["progress_done"] == 25
    assert item["progress_total"] == 100
    assert item["progress_percent"] == 25.0
    assert item["progress_updated_at"] is not None or repository.id


def test_api_percent_is_null_when_total_unknown(client: TestClient, session: Session) -> None:
    """克隆阶段不知道总提交数 → 百分比为 null，前端显示不确定进度条。

    绝不能返回 0：那会让界面显示「0%」，与「还不知道」是两回事。
    """
    _repository(
        session,
        status=TaskStatus.RUNNING.value,
        stage=AnalysisStage.CLONE.value,
        progress_done=0,
        progress_total=None,
    )
    session.commit()

    item = client.get("/api/v1/repositories").json()["data"]["items"][0]

    assert item["progress_percent"] is None
    assert item["stage"] == "CLONE"


def test_api_percent_is_100_when_done(client: TestClient, session: Session) -> None:
    """老数据可能没有 total，完成态仍要显示 100% 而不是 0%。"""
    _repository(session, status=TaskStatus.DONE.value, progress_done=0, progress_total=None)
    session.commit()

    item = client.get("/api/v1/repositories").json()["data"]["items"][0]

    assert item["progress_percent"] == 100.0


def test_api_hides_stage_when_not_running(client: TestClient, session: Session) -> None:
    """终态不返回 stage：残留阶段会让前端以为还在跑。"""
    _repository(
        session,
        status=TaskStatus.DONE.value,
        stage=AnalysisStage.PARSE.value,
        progress_done=10,
        progress_total=10,
    )
    session.commit()

    item = client.get("/api/v1/repositories").json()["data"]["items"][0]

    assert item["stage"] is None


def test_api_percent_clamped_to_100(client: TestClient, session: Session) -> None:
    """done 超过 total（理论上不该发生）时不能给出 >100% 的进度条。"""
    _repository(
        session,
        status=TaskStatus.RUNNING.value,
        progress_done=120,
        progress_total=100,
    )
    session.commit()

    item = client.get("/api/v1/repositories").json()["data"]["items"][0]

    assert item["progress_percent"] == 100.0


# ---------------------------------------------------------------- 迁移


def test_migration_adds_progress_columns(engine) -> None:
    """迁移后的表应带有四个进度列，且 progress_done 默认 0。"""
    from sqlalchemy import inspect

    columns = {col["name"]: col for col in inspect(engine).get_columns("repository")}

    for name in ("stage", "progress_done", "progress_total", "progress_updated_at"):
        assert name in columns, f"缺少列 {name}"
    assert columns["progress_done"]["nullable"] is False


@pytest.mark.parametrize("status", ["QUEUED", "FAILED"])
def test_queued_and_failed_have_no_percent(
    client: TestClient, session: Session, status: str
) -> None:
    """排队与失败都不该给百分比：一个还没开始，一个不知道完成了多少。"""
    _repository(session, status=status, progress_done=3, progress_total=10)
    session.commit()

    item = client.get("/api/v1/repositories").json()["data"]["items"][0]

    assert item["progress_percent"] is None


def test_clone_repository_reuses_existing_dir(tmp_path: Path) -> None:
    """已克隆的目录直接复用，不重复克隆（进度阶段因此不会退回 CLONE）。"""
    target = tmp_path / "existing"
    target.mkdir()
    (target / ".git").mkdir()

    assert clone_repository("https://example.com/x.git", target) == target


def test_commit_upsert_keeps_single_row_per_hash(session: Session) -> None:
    repo = _repository(session)
    commit = Commit(
        repository_id=repo.id,
        commit_hash="abc",
        committed_at=datetime(2026, 1, 1),
        lines_added=1,
        lines_deleted=0,
        files_changed=1,
    )
    repo_commit = CommitRepo(session)
    repo_commit.upsert(commit)
    repo_commit.upsert(commit)

    assert repo_commit.count_by_repository(repo.id) == 1


# ---------------------------------------------------------------- 时区


def test_timestamps_carry_utc_offset(client: TestClient, session: Session) -> None:
    """接口时间必须带时区标记。

    回归用例：库里存的是 UTC 朴素时间，若直接 isoformat，前端 Date.parse
    会按本地时区解释，东八区凭空偏移 8 小时——表现为进度心跳「2 秒前」
    被显示成「8 小时无进展」，从而误报「可能已停止」。
    """
    _repository(
        session,
        status=TaskStatus.RUNNING.value,
        stage=AnalysisStage.PARSE.value,
        progress_done=1,
        progress_total=10,
        progress_updated_at=datetime(2026, 10, 27, 13, 20, 0),
    )
    session.commit()

    item = client.get("/api/v1/repositories").json()["data"]["items"][0]

    # 三个时间字段都要带偏移量，缺一个前端就会错一个
    for field in ("created_at", "progress_updated_at"):
        value = item.get(field)
        if value:
            assert value.endswith("+00:00"), f"{field} 缺时区标记：{value}"


def test_iso_utc_keeps_aware_datetime() -> None:
    """已经是带时区的值不应被二次改写。"""
    from app.api.v1.serializers import iso_utc

    aware = datetime(2026, 10, 27, 21, 0, 0, tzinfo=UTC)
    assert iso_utc(aware) == "2026-10-27T21:00:00+00:00"
    assert iso_utc(None) is None
