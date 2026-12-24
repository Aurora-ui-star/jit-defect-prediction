"""SZZ 缺陷标注测试（任务 3.6 / 3.7 / 3.10）。

验证方式：对构造的含修复提交样例仓库标注结果符合预期；覆盖「候选本身是修复型则跳过」边界。
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from app.offline import (
    GitRepo,
    classify_defect_type,
    defect_introducing_commits,
    label_defect_introducing,
    label_defect_types,
    suspect_commits,
)

A_PY = "a.py"
T1 = "2026-01-01T10:00:00+00:00"
T2 = "2026-01-11T10:00:00+00:00"
T3 = "2026-01-21T10:00:00+00:00"


def _git(path: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(path), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return result.stdout.strip()


def _commit(path: Path, message: str, when: str) -> str:
    env = {
        **_base_env(),
        "GIT_AUTHOR_DATE": when,
        "GIT_COMMITTER_DATE": when,
    }
    subprocess.run(
        ["git", "-C", str(path), "commit", "-q", "-m", message],
        env=env,
        check=True,
        capture_output=True,
    )
    return _git(path, "rev-parse", "HEAD")


def _base_env() -> dict[str, str]:
    import os

    return {
        **os.environ,
        "GIT_AUTHOR_NAME": "Alice",
        "GIT_AUTHOR_EMAIL": "alice@example.com",
        "GIT_COMMITTER_NAME": "Alice",
        "GIT_COMMITTER_EMAIL": "alice@example.com",
    }


@pytest.fixture()
def szz_repo(tmp_path: Path) -> Path:
    """三提交：非修复引入 → 修复改到那一行 → 再改一次。"""
    path = tmp_path / "szz"
    path.mkdir()
    _git(path, "init", "-q")

    (path / A_PY).write_text("l1\nl2\nl3\n", encoding="utf-8")
    _git(path, "add", "-A")
    _commit(path, "feat: 读取 config 配置", T1)

    (path / A_PY).write_text("l1\nl2-fixed\nl3\n", encoding="utf-8")
    _git(path, "add", "-A")
    _commit(path, "fix: 修复配置读取的空指针问题", T2)

    (path / A_PY).write_text("l1\nl2-fixed\nl3\nextra\n", encoding="utf-8")
    _git(path, "add", "-A")
    _commit(path, "feat: 追加一行", T3)
    return path


@pytest.fixture()
def fix_introduces_bug_repo(tmp_path: Path) -> Path:
    """候选提交本身是修复型提交：用于验证「跳过」规则。"""
    path = tmp_path / "skip"
    path.mkdir()
    _git(path, "init", "-q")

    (path / A_PY).write_text("l1\nl2\n", encoding="utf-8")
    _git(path, "add", "-A")
    _commit(path, "fix: 修复问题甲", T1)

    (path / A_PY).write_text("l1\nl2-fixed\n", encoding="utf-8")
    _git(path, "add", "-A")
    _commit(path, "fix: 修复问题乙", T2)
    return path


def test_changed_line_ranges_ignores_pure_additions(szz_repo: Path) -> None:
    repo = GitRepo(szz_repo)
    head = _git(szz_repo, "rev-parse", "HEAD")

    # 第三次提交只新增了一行（旧侧行数为 0），不参与回溯
    assert repo.changed_line_ranges(head) == {}


def test_suspect_commits_blames_modified_line(szz_repo: Path) -> None:
    repo = GitRepo(szz_repo)
    root = _git(szz_repo, "rev-list", "--max-parents=0", "HEAD")
    fix = _git(szz_repo, "rev-parse", "HEAD^")

    assert repo.changed_line_ranges(fix) == {A_PY: [(2, 1)]}
    assert suspect_commits(repo, fix) == {root}


def test_defect_introducing_labels(szz_repo: Path) -> None:
    repo = GitRepo(szz_repo)
    root = _git(szz_repo, "rev-list", "--max-parents=0", "HEAD")
    fix = _git(szz_repo, "rev-parse", "HEAD^")
    head = _git(szz_repo, "rev-parse", "HEAD")

    labels = label_defect_introducing(repo)

    assert defect_introducing_commits(repo) == {root}
    assert labels == {root: True, fix: False, head: False}


def test_fix_commit_is_skipped_as_candidate(fix_introduces_bug_repo: Path) -> None:
    repo = GitRepo(fix_introduces_bug_repo)

    # 候选（第一次提交）本身是修复型提交 → 跳过，误标数为 0
    assert label_defect_introducing(repo) == dict.fromkeys(
        [commit.hash for commit in repo.timeline()], False
    )


def test_label_defect_types_of_introducing_commit(szz_repo: Path) -> None:
    repo = GitRepo(szz_repo)
    root = _git(szz_repo, "rev-list", "--max-parents=0", "HEAD")

    # 引入缺陷的提交信息含 config → 判为「配置」
    assert label_defect_types(repo) == {root: "配置"}


def test_classify_defect_type_known_and_unknown() -> None:
    assert classify_defect_type("fix: avoid NPE when config missing") == "空指针"
    assert classify_defect_type("fix: resolve deadlock on shutdown") == "并发"
    assert classify_defect_type("fix: 修复空指针") == "空指针"
    assert classify_defect_type("feat: 新增样本集导出") is None


def test_classify_defect_type_does_not_match_inside_words() -> None:
    # "rapid" 里含 "api"、"closing" 里含 "clos" 之类不应误命中
    assert classify_defect_type("feat: rapid iteration on the parser") != "接口契约"


def test_defect_introducing_map_limits_to_recent_window(szz_repo: Path) -> None:
    """只回溯分析窗口（最近 limit 个提交）内的修复型提交；窗口外的修复不参与。"""
    from app.offline.szz import defect_introducing_map

    repo = GitRepo(szz_repo)
    root = _git(szz_repo, "rev-list", "--max-parents=0", "HEAD")
    fix = _git(szz_repo, "rev-parse", "HEAD^")

    # 窗口覆盖最近 2 条（fix、head）→ 修复提交 fix 回溯出 root
    assert defect_introducing_map(repo, limit=2) == {root: {fix}}
    # 窗口只覆盖最近 1 条（head，非修复）→ 不回溯任何修复提交
    assert defect_introducing_map(repo, limit=1) == {}
