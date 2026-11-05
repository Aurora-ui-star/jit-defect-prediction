"""解析阶段落库「提交 → 模块」的测试（任务 7.10）。"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.offline import parse_and_persist
from app.repositories import CommitRepo, RepositoryRepo

URL = "https://github.com/example/multi-module"


def _git(path: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(path), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )


def _commit(path: Path) -> None:
    env = {
        **os.environ,
        "GIT_AUTHOR_DATE": "2026-01-01T10:00:00+00:00",
        "GIT_COMMITTER_DATE": "2026-01-01T10:00:00+00:00",
        "GIT_AUTHOR_NAME": "测试",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "测试",
        "GIT_COMMITTER_EMAIL": "test@example.com",
    }
    subprocess.run(
        ["git", "-C", str(path), "commit", "-q", "-m", "首次提交"],
        env=env,
        check=True,
        capture_output=True,
    )


@pytest.fixture()
def multi_module_repo(tmp_path: Path) -> Path:
    """一次提交同时改动 core / web 两个模块与一个根目录文件。"""
    path = tmp_path / "repo"
    path.mkdir()
    _git(path, "init", "-q")
    (path / "core").mkdir()
    (path / "web").mkdir()
    (path / "core" / "a.py").write_text("print('a')\n", encoding="utf-8")
    (path / "web" / "b.js").write_text("console.log('b')\n", encoding="utf-8")
    (path / "README.md").write_text("# demo\n", encoding="utf-8")
    _git(path, "add", "-A")
    _commit(path)
    return path


def test_parse_persists_modules(session: Session, multi_module_repo: Path) -> None:
    repository = RepositoryRepo(session).upsert(URL)
    session.commit()

    parse_and_persist(session, repository, multi_module_repo)

    commit = CommitRepo(session).list_by_repository(repository.id)[0]
    assert commit.modules == ["(root)", "core", "web"]
    assert commit.files_changed == 3
    # 每个文件各新增 1 行，行级定位只记录新增行
    assert commit.changed_lines == {
        "README.md": [[1, 1]],
        "core/a.py": [[1, 1]],
        "web/b.js": [[1, 1]],
    }
    # B6：同一次解析还要落 diff 行，供源码展示与行级高亮
    assert set(commit.file_diffs) == {"README.md", "core/a.py", "web/b.js"}
    assert commit.file_diffs["core/a.py"][0] == {
        "line": 1,
        "type": "add",
        "content": "print('a')",
        "in_change": True,
    }


def test_reanalysis_updates_modules_in_place(session: Session, multi_module_repo: Path) -> None:
    """重新分析走幂等 upsert，模块列表被回填而不是新增行。"""
    repository = RepositoryRepo(session).upsert(URL)
    session.commit()
    parse_and_persist(session, repository, multi_module_repo)

    parse_and_persist(session, repository, multi_module_repo)

    commits = CommitRepo(session).list_by_repository(repository.id)
    assert len(commits) == 1
    assert commits[0].modules == ["(root)", "core", "web"]
