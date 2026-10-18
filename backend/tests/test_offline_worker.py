"""离线分析 worker 测试（任务 3.11）。

验证 design D1 的「数据库任务状态 + 独立进程轮询」：worker 能拾取 QUEUED 任务、
驱动到 DONE，并在失败时置 FAILED 而不拖垮后续任务。
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.models.repository import TaskStatus
from app.offline import worker
from app.repositories import CommitRepo, RepositoryRepo

T1 = "2026-01-01T10:00:00+00:00"
T2 = "2026-01-02T10:00:00+00:00"
URL = "https://github.com/example/worker-sample"
BAD_URL = "https://github.com/example/does-not-exist-xyz"


def _git(path: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(path), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return result.stdout.strip()


def _commit(path: Path, message: str, when: str) -> None:
    env = {
        **os.environ,
        "GIT_AUTHOR_DATE": when,
        "GIT_COMMITTER_DATE": when,
        "GIT_AUTHOR_NAME": "测试",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "测试",
        "GIT_COMMITTER_EMAIL": "test@example.com",
    }
    subprocess.run(
        ["git", "-C", str(path), "commit", "-q", "-m", message],
        env=env,
        check=True,
        capture_output=True,
    )


@pytest.fixture()
def git_repo(tmp_path: Path) -> Path:
    """两次提交的样例仓库。"""
    path = tmp_path / "sample"
    path.mkdir()
    _git(path, "init", "-q")
    for index, when in enumerate((T1, T2), start=1):
        (path / "a.py").write_text(
            "\n".join(f"l{i}" for i in range(index + 1)) + "\n", encoding="utf-8"
        )
        _git(path, "add", "-A")
        _commit(path, f"提交 {index}", when)
    return path


def _seed(session: Session, *, url: str = URL, max_commits: int = 2000):
    repo = RepositoryRepo(session).upsert(url, max_commits=max_commits)
    session.commit()
    return repo


def test_repo_dir_is_stable_per_repository(tmp_path: Path) -> None:
    """克隆目录按仓库 id 命名，重试时能复用已克隆内容。"""
    repo = worker.Repository(id=7, url=URL, max_commits=2000, status="QUEUED")
    assert worker.repo_dir_for(tmp_path, repo) == tmp_path / "repo-7"


def test_run_once_returns_zero_without_pending(session: Session, tmp_path: Path) -> None:
    """没有排队任务时不处理任何仓库。"""
    assert worker.run_once(session, workspace=tmp_path) == 0


def test_run_once_skips_done_and_failed(session: Session, tmp_path: Path) -> None:
    """只拾取 QUEUED，已完成与失败的不重复处理。"""
    RepositoryRepo(session).upsert(URL, status=TaskStatus.DONE.value)
    RepositoryRepo(session).upsert(BAD_URL, status=TaskStatus.FAILED.value)
    session.commit()

    assert worker.run_once(session, workspace=tmp_path) == 0


def test_worker_drives_queued_task_to_done(
    session: Session, git_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """核心场景：QUEUED 任务经 worker 处理后变为 DONE，提交落库。"""
    repository = _seed(session)

    # 用本地样例仓库替代网络克隆，避免测试依赖外网
    def fake_clone(url: str, dest: str | Path, *, timeout: int = 600) -> Path:
        target = Path(dest)
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            subprocess.run(["git", "clone", "-q", str(git_repo), str(target)], check=True)
        return target

    monkeypatch.setattr(worker, "clone_repository", fake_clone)

    handled = worker.run_once(session, workspace=tmp_path)

    assert handled == 1
    session.refresh(repository)
    assert repository.status == TaskStatus.DONE.value
    assert CommitRepo(session).count_by_repository(repository.id) == 2


def test_worker_marks_failed_when_clone_fails(
    session: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """克隆失败置 FAILED，且不抛异常拖垮整个轮次。"""
    repository = _seed(session, url=BAD_URL)

    def broken_clone(url: str, dest: str | Path, *, timeout: int = 600) -> Path:
        raise worker.CloneError(f"克隆失败：{url}")

    monkeypatch.setattr(worker, "clone_repository", broken_clone)

    assert worker.run_once(session, workspace=tmp_path) == 1
    session.refresh(repository)
    assert repository.status == TaskStatus.FAILED.value


def test_one_failure_does_not_block_others(
    session: Session, git_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """一个仓库失败不影响同一轮里的其他仓库。"""
    bad = _seed(session, url=BAD_URL)
    good = _seed(session)

    def selective_clone(url: str, dest: str | Path, *, timeout: int = 600) -> Path:
        if url == BAD_URL:
            raise worker.CloneError(f"克隆失败：{url}")
        target = Path(dest)
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            subprocess.run(["git", "clone", "-q", str(git_repo), str(target)], check=True)
        return target

    monkeypatch.setattr(worker, "clone_repository", selective_clone)

    assert worker.run_once(session, workspace=tmp_path) == 2
    session.refresh(bad)
    session.refresh(good)
    assert bad.status == TaskStatus.FAILED.value
    assert good.status == TaskStatus.DONE.value


def test_second_run_is_idempotent(
    session: Session, git_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """处理完的任务不再是 QUEUED，第二次轮次不会重复处理。"""
    repository = _seed(session)

    def fake_clone(url: str, dest: str | Path, *, timeout: int = 600) -> Path:
        target = Path(dest)
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            subprocess.run(["git", "clone", "-q", str(git_repo), str(target)], check=True)
        return target

    monkeypatch.setattr(worker, "clone_repository", fake_clone)

    assert worker.run_once(session, workspace=tmp_path) == 1
    assert worker.run_once(session, workspace=tmp_path) == 0
    assert CommitRepo(session).count_by_repository(repository.id) == 2


def test_main_once_mode_exits_cleanly(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """--once 模式跑一轮即返回 0，便于脚本化调用。"""
    monkeypatch.setattr(worker, "ensure_schema", lambda: None)
    calls: list[int] = []

    class FakeSessionCtx:
        """充当 sessionmaker 产出的会话上下文管理器。"""

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    # SessionLocal 是 sessionmaker：调用它才返回会话，故这里替换为可调用的工厂
    monkeypatch.setattr(worker, "SessionLocal", lambda: FakeSessionCtx())
    monkeypatch.setattr(
        worker, "run_once", lambda session, workspace=None: calls.append(1) or 0
    )

    assert worker.main(["--once", "--workspace", str(tmp_path)]) == 0
    assert calls == [1]
