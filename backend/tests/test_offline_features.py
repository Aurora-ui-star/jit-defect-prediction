"""离线分析层测试：仓库访问、规模/分散度与历史/经验特征的计算口径。

验证方式对应任务 4.1 与 4.2。
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from app.offline import (
    ALL_FEATURES,
    FileChange,
    GitRepo,
    commit_features,
    commit_size_and_diffusion,
    entropy,
    history_features,
    is_bugfix,
    size_and_diffusion,
)

A_PY = "a.py"
B_PY = "sub/b.py"
C_PY = "sub/c.py"

T1 = "2026-01-01T10:00:00+00:00"
T2 = "2026-01-11T10:00:00+00:00"
T3 = "2026-02-20T10:00:00+00:00"


def _git(path: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(path), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return result.stdout.strip()


def _commit(path: Path, message: str, when: str, name: str, email: str) -> None:
    env = {
        **os.environ,
        "GIT_AUTHOR_DATE": when,
        "GIT_COMMITTER_DATE": when,
        "GIT_AUTHOR_NAME": name,
        "GIT_AUTHOR_EMAIL": email,
        "GIT_COMMITTER_NAME": name,
        "GIT_COMMITTER_EMAIL": email,
    }
    subprocess.run(
        ["git", "-C", str(path), "commit", "-q", "-m", message],
        env=env,
        check=True,
        capture_output=True,
    )


def _head(path: Path) -> str:
    return _git(path, "rev-parse", "HEAD")


def _root(path: Path) -> str:
    return _git(path, "rev-list", "--max-parents=0", "HEAD")


@pytest.fixture()
def git_repo(tmp_path: Path) -> Path:
    """两次提交的样例仓库，变更量已知。"""
    path = tmp_path / "sample"
    path.mkdir()
    _git(path, "init", "-q")
    _git(path, "config", "user.email", "test@example.com")
    _git(path, "config", "user.name", "测试")

    (path / A_PY).write_text("l1\nl2\nl3\nl4\n", encoding="utf-8")
    (path / "sub").mkdir()
    (path / "sub" / "b.py").write_text("x\ny\n", encoding="utf-8")
    _git(path, "add", "-A")
    _commit(path, "初始提交", T1, "测试", "test@example.com")

    (path / A_PY).write_text("l1\nl2\nl3\nl4\nl5\nl6\n", encoding="utf-8")
    (path / "sub" / "c.py").write_text("p\nq\n", encoding="utf-8")
    _git(path, "add", "-A")
    _commit(path, "第二次提交", T3, "测试", "test@example.com")
    return path


@pytest.fixture()
def history_repo(tmp_path: Path) -> Path:
    """三次提交、两位作者、时间可控，用于历史类特征。"""
    path = tmp_path / "history"
    path.mkdir()
    _git(path, "init", "-q")

    (path / A_PY).write_text("l1\nl2\nl3\n", encoding="utf-8")
    _git(path, "add", "-A")
    _commit(path, "初始提交", T1, "Alice", "alice@example.com")

    (path / A_PY).write_text("l1\nl2\nl3\nl4\n", encoding="utf-8")
    _git(path, "add", "-A")
    _commit(path, "feat: 增加一行", T2, "Bob", "bob@example.com")

    (path / A_PY).write_text("l1\nl2\nl3\nl4\nl5\n", encoding="utf-8")
    (path / "sub").mkdir()
    (path / "sub" / "c.py").write_text("p\n", encoding="utf-8")
    _git(path, "add", "-A")
    _commit(path, "fix: 修复空指针 bug", T3, "Alice", "alice@example.com")
    return path


def test_root_commit_has_no_parent(git_repo: Path) -> None:
    repo = GitRepo(git_repo)

    assert repo.parent(_root(git_repo)) is None
    assert repo.parent(_head(git_repo)) is not None


def test_changed_files_of_root_commit(git_repo: Path) -> None:
    repo = GitRepo(git_repo)

    assert repo.changed_files(_root(git_repo)) == [
        FileChange(path=A_PY, added=4, deleted=0),
        FileChange(path=B_PY, added=2, deleted=0),
    ]


def test_size_and_diffusion_of_second_commit(git_repo: Path) -> None:
    features = commit_size_and_diffusion(GitRepo(git_repo), _head(git_repo))

    assert features["NF"] == 2  # a.py 与 sub/c.py
    assert features["ND"] == 2  # 根目录与 sub
    assert features["NS"] == 2  # 子系统 = 顶层目录
    assert features["LA"] == 4  # 2 + 2
    assert features["LD"] == 0
    assert features["LT"] == 4  # 仅 a.py 变更前有 4 行；c.py 此前不存在
    assert features["Entropy"] == pytest.approx(1.0)


def test_root_commit_has_no_lines_before(git_repo: Path) -> None:
    assert commit_size_and_diffusion(GitRepo(git_repo), _root(git_repo))["LT"] == 0


def test_lines_before_handles_missing_file_and_no_parent(git_repo: Path) -> None:
    repo = GitRepo(git_repo)
    parent = repo.parent(_head(git_repo))

    assert repo.lines_before(parent, A_PY) == 4
    assert repo.lines_before(parent, C_PY) == 0  # 本次新增
    assert repo.lines_before(None, A_PY) == 0


def test_entropy_is_zero_for_single_file() -> None:
    assert entropy([FileChange(path=A_PY, added=3, deleted=1)]) == 0.0


def test_entropy_is_zero_when_no_lines_changed() -> None:
    assert entropy([FileChange(path=A_PY, added=0, deleted=0)]) == 0.0


def test_entropy_is_one_for_two_evenly_changed_files() -> None:
    changes = [
        FileChange(path=A_PY, added=2, deleted=0),
        FileChange(path=B_PY, added=0, deleted=2),
    ]

    assert entropy(changes) == pytest.approx(1.0)


def test_root_only_change_counts_one_directory_and_subsystem() -> None:
    features = size_and_diffusion([FileChange(path=A_PY, added=1, deleted=0)], {})

    assert features["NF"] == 1
    assert features["ND"] == 1
    assert features["NS"] == 1


def test_nested_paths_count_distinct_directories_but_one_subsystem() -> None:
    changes = [
        FileChange(path="svc/a/x.py", added=1, deleted=0),
        FileChange(path="svc/a/y.py", added=1, deleted=0),
        FileChange(path="svc/b/z.py", added=1, deleted=0),
    ]

    features = size_and_diffusion(changes, {})

    assert features["NF"] == 3
    assert features["ND"] == 2  # svc/a 与 svc/b
    assert features["NS"] == 1  # 同一顶层目录 svc


def test_is_bugfix_matches_keywords_only_as_whole_words() -> None:
    assert is_bugfix("fix: 修复空指针")
    assert is_bugfix("Bug 1234 fixed")
    assert is_bugfix("closes issue #12")
    assert not is_bugfix("feat: 新增样本集导出")
    assert not is_bugfix("prefix 与 fixture 不应命中")


def test_history_features_of_third_commit(history_repo: Path) -> None:
    repo = GitRepo(history_repo)
    head = _head(history_repo)

    current = repo.commit_info(head)
    prior = repo.history_before(head)
    features = history_features(current, prior)

    assert current.email == "alice@example.com"
    assert current.files == (A_PY, C_PY)
    assert [info.email for info in prior] == ["alice@example.com", "bob@example.com"]
    assert features["FIX"] == 1.0  # 提交信息为 fix
    assert features["EXP"] == 1.0  # 此前 Alice 只有 1 次提交
    assert features["SEXP"] == 1.0  # 且落在被修改子系统内
    assert features["REXP"] == 1.0  # 在 90 天窗口内
    assert features["NDEV"] == 2.0  # Alice 与 Bob 都改过 a.py
    assert features["NUC"] == 2.0  # 两个历史提交改过被修改文件
    assert features["AGE"] == pytest.approx(40.0)  # a.py 距上次修改 40 天


def test_history_features_of_root_commit_are_all_zero(history_repo: Path) -> None:
    repo = GitRepo(history_repo)
    root = _root(history_repo)

    prior = repo.history_before(root)
    features = history_features(repo.commit_info(root), prior)

    assert prior == []
    assert features == dict.fromkeys(("FIX", "NDEV", "AGE", "SEXP", "REXP", "EXP", "NUC"), 0.0)


def test_history_before_root_commit_is_empty(git_repo: Path) -> None:
    repo = GitRepo(git_repo)

    assert repo.history_before(_root(git_repo)) == []


def test_timeline_is_first_parent_and_cached(history_repo: Path) -> None:
    repo = GitRepo(history_repo)

    timeline = repo.timeline()
    stored = repo.timeline()

    assert [info.message for info in timeline] == [
        "初始提交",
        "feat: 增加一行",
        "fix: 修复空指针 bug",
    ]
    assert stored is timeline  # 命中缓存，不重复调用 git


def test_commit_features_returns_all_fourteen(history_repo: Path) -> None:
    features = commit_features(GitRepo(history_repo), _head(history_repo))

    assert set(features) == set(ALL_FEATURES)
    assert len(features) == 14
    assert features["NF"] == 2
    assert features["NS"] == 2
    assert features["LA"] == 2  # a.py 与 sub/c.py 各新增 1 行
    assert features["LT"] == 4  # a.py 变更前 4 行
    assert features["FIX"] == 1.0
