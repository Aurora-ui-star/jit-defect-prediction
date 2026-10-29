"""时间线缓存与逐个读取的一致性测试（任务 12.1 / 12.2 / 12.3）。

优化把「逐提交/逐文件的 git 进程」换成「一次 git log + 一次 cat-file --batch」，
这里验证两条路径的结果完全一致，避免为了提速改坏取值。
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from app.offline import GitRepo

T1 = "2026-01-01T10:00:00+00:00"
T2 = "2026-01-02T10:00:00+00:00"
T3 = "2026-01-03T10:00:00+00:00"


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
        "GIT_AUTHOR_NAME": "Alice",
        "GIT_AUTHOR_EMAIL": "alice@example.com",
        "GIT_COMMITTER_NAME": "Alice",
        "GIT_COMMITTER_EMAIL": "alice@example.com",
    }
    subprocess.run(
        ["git", "-C", str(path), "commit", "-q", "-m", message],
        env=env,
        check=True,
        capture_output=True,
    )


@pytest.fixture()
def repo_path(tmp_path: Path) -> Path:
    path = tmp_path / "repo"
    path.mkdir()
    _git(path, "init", "-q")

    (path / "a.py").write_text("l1\nl2\nl3\n", encoding="utf-8")
    (path / "sub").mkdir()
    (path / "sub" / "b.py").write_text("x\ny\n", encoding="utf-8")
    _git(path, "add", "-A")
    _commit(path, "初始提交", T1)

    (path / "a.py").write_text("l1\nl2\nl3\nl4\n", encoding="utf-8")
    (path / "sub" / "c.py").write_text("p\n", encoding="utf-8")
    _git(path, "add", "-A")
    _commit(path, "第二次提交", T2)

    (path / "a.py").unlink()
    _git(path, "add", "-A")
    _commit(path, "删除文件", T3)
    return path


def test_cached_changed_files_matches_direct_read(repo_path: Path) -> None:
    cached = GitRepo(repo_path)
    hashes = [commit.hash for commit in cached.timeline()]
    direct = GitRepo(repo_path)  # 不建时间线，走 git show --numstat

    for commit_hash in hashes:
        assert cached.changed_files(commit_hash) == direct.changed_files(commit_hash)


def test_lines_before_many_matches_single_read(repo_path: Path) -> None:
    repo = GitRepo(repo_path)
    head = _git(repo_path, "rev-parse", "HEAD")
    parent = repo.parent(head)
    assert parent is not None

    batch = repo.lines_before_many(parent, ["a.py", "missing.py"])

    assert batch["a.py"] == repo.lines_before(parent, "a.py") == 4
    assert batch["missing.py"] == 0


def test_lines_before_handles_no_parent(repo_path: Path) -> None:
    repo = GitRepo(repo_path)

    assert repo.lines_before_many(None, ["a.py"]) == {}
    assert repo.lines_before(None, "a.py") == 0


def test_parent_uses_timeline_index(repo_path: Path) -> None:
    repo = GitRepo(repo_path)
    timeline = repo.timeline()

    assert repo.parent(timeline[0].hash) is None
    assert repo.parent(timeline[1].hash) == timeline[0].hash
    assert repo.parent(timeline[2].hash) == timeline[1].hash


def test_timeline_entries_carry_changes(repo_path: Path) -> None:
    repo = GitRepo(repo_path)

    timeline = repo.timeline()

    assert [change.path for change in timeline[0].changes] == ["a.py", "sub/b.py"]
    assert [change.path for change in timeline[1].changes] == ["a.py", "sub/c.py"]
    # 删除文件：旧文件记为纯删除
    assert [change.path for change in timeline[2].changes] == ["a.py"]
    assert timeline[2].changes[0].deleted == 4
