# === AI 辅助说明 ===
# 本文件共 36 条测试用例
# [AI生成]：0 条
# [AI生成-人工修改]：34 条
# [手写]：2 条
# 使用工具：DeepSeek Harness（deepseek-v3.2）
# 提示词见：prompts/unit_features_01.md
"""Kamei 14 维特征的纯函数单元测试（不触碰 git 子进程与数据库）。

覆盖策略：等价类划分 + 边界值分析。
- 等价类：根目录文件 / 子目录文件 / 多级目录；有缺陷修复关键词 / 无关键词。
- 边界值：空文件列表、单文件、变更行数为 0、历史窗口边界（恰好 90 天）。

核心业务断言均经人工逐条复核（AI-R4），断言注释统一为 ``# Assert（已复核）``。
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from app.offline.features import (
    ALL_FEATURES,
    FEATURE_TO_COLUMN,
    HISTORY_FEATURES,
    REXP_WINDOW_DAYS,
    SIZE_FEATURES,
    commit_features,
    commit_features_many,
    commit_size_and_diffusion,
    dirname_of,
    entropy,
    history_features,
    is_bugfix,
    size_and_diffusion,
    subsystem_of,
)
from app.offline.repo import CommitInfo, FileChange

NOW = datetime(2026, 1, 10, 12, 0, 0)


def make_change(path: str, added: int = 1, deleted: int = 0) -> FileChange:
    """构造一个文件级变更（Arrange 的公共辅助）。"""
    return FileChange(path=path, added=added, deleted=deleted)


def make_commit(
    commit_hash: str,
    *,
    email: str = "dev@example.com",
    committed_at: datetime = NOW,
    message: str = "refactor",
    files: tuple[str, ...] = ("src/a.py",),
) -> CommitInfo:
    """构造一条提交元信息（Arrange 的公共辅助）。"""
    return CommitInfo(
        hash=commit_hash,
        author="Dev",
        email=email,
        committed_at=committed_at,
        message=message,
        files=files,
    )


# --------------------------------------------------------------------------- #
# dirname_of / subsystem_of：路径归一化的等价类与边界
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("src/app/main.py", "src/app"),  # 正常：多级目录
        ("src/main.py", "src"),  # 正常：单级目录
        ("main.py", ""),  # 边界：根目录文件
        ("", ""),  # 边界：空路径
        ("src\\app\\main.py", "src/app"),  # 正常：Windows 分隔符被归一化
        ("src/app/", "src/app"),  # 边界：尾部斜杠保留前一段作为父目录
    ],
)
# 来源：[AI生成-人工修改]
def test_dirname_of_returns_parent_directory(path: str, expected: str) -> None:
    """等价类：有父目录 / 无父目录；边界：空串、尾部斜杠、反斜杠。"""
    # Arrange：参数已就位
    # Act
    result = dirname_of(path)
    # Assert（已复核）
    assert result == expected


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("src/app/main.py", "src"),  # 正常：取顶层目录
        ("a/b/c/d.py", "a"),  # 正常：多级只取第一段
        ("main.py", ""),  # 边界：根目录文件
        ("./x/y.py", "."),  # 边界：显式当前目录前缀
        ("src\\main.py", "src"),  # 正常：Windows 分隔符
    ],
)
# 来源：[AI生成-人工修改]
def test_subsystem_of_returns_top_level_directory(path: str, expected: str) -> None:
    """等价类：有子系统 / 无子系统；边界：`.` 前缀与反斜杠。"""
    # Arrange：参数已就位
    # Act
    result = subsystem_of(path)
    # Assert（已复核）
    assert result == expected


# --------------------------------------------------------------------------- #
# entropy：变更熵的边界与退化
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ([], 0.0),  # 边界：没有文件
        ([make_change("a.py", 5)], 0.0),  # 边界：单文件，熵为 0
        ([make_change("a.py", 0), make_change("b.py", 0)], 0.0),  # 边界：变更行数为 0 被过滤
        ([make_change("a.py", 1), make_change("b.py", 1)], 1.0),  # 正常：均分 → log2(2)=1
        (
            [make_change("a.py", 2), make_change("b.py", 2), make_change("c.py", 2)],
            pytest.approx(1.584962500721156),
        ),  # 正常：三均分 → log2(3)
    ],
)
# 来源：[AI生成-人工修改]
def test_entropy_follows_information_entropy(changes, expected: float) -> None:
    """等价类：单文件 / 多文件均分；边界：空列表、全零变更。"""
    # Arrange：参数已就位
    # Act
    result = entropy(changes)
    # Assert（已复核）
    assert result == expected


# --------------------------------------------------------------------------- #
# is_bugfix：关键词与词边界
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("fix: crash on startup", True),  # 正常：fix
        ("Fix bug in parser", True),  # 正常：大小写不敏感
        ("hotfix release", True),  # 正常：hotfix 是一个独立词
        ("defect #42 resolved", True),  # 正常：多个关键词
        ("add new feature", False),  # 正常：无关键词
        ("prefix the string", False),  # 边界：prefix 不是 fix（词边界）
        ("bugfix for parser", False),  # 边界：bugfix 不是 bug/fix 独立词
        ("", False),  # 边界：空提交信息
    ],
)
# 来源：[AI生成-人工修改]
def test_is_bugfix_matches_keywords_with_word_boundary(message: str, expected: bool) -> None:
    """等价类：含关键词 / 不含；边界：词内出现、空串。"""
    # Arrange：参数已就位
    # Act
    result = is_bugfix(message)
    # Assert（已复核）
    assert result is expected


# --------------------------------------------------------------------------- #
# size_and_diffusion：规模与分散度 7 项
# --------------------------------------------------------------------------- #
# 来源：[AI生成-人工修改]
def test_size_and_diffusion_counts_unique_subsystems_and_dirs() -> None:
    """正常：多文件跨子系统时 NS/ND/NF/LA/LD/LT 各自成立。"""
    # Arrange
    changes = [
        make_change("src/app/a.py", added=3, deleted=1),
        make_change("src/lib/b.py", added=2, deleted=0),
        make_change("docs/readme.md", added=1, deleted=1),
    ]
    lines_before = {"src/app/a.py": 10, "src/lib/b.py": 20}

    # Act
    result = size_and_diffusion(changes, lines_before)

    # Assert（已复核）
    assert result["NS"] == 2.0  # src / src / docs → 2 个不同子系统（src 重复）
    assert result["ND"] == 3.0  # src/app / src/lib / docs
    assert result["NF"] == 3.0
    assert result["LA"] == 6.0
    assert result["LD"] == 2.0
    assert result["LT"] == 30.0  # 缺失的 docs/readme.md 按 0 计
    assert result["Entropy"] > 0.0


# 来源：[手写]
def test_size_and_diffusion_with_no_changes_returns_zeros() -> None:
    """提交里没有文件变更时，7 个规模特征都是 0。"""
    changes: list[FileChange] = []

    result = size_and_diffusion(changes, {})

    # Assert（已复核）
    assert result == {
        "NS": 0.0,
        "ND": 0.0,
        "NF": 0.0,
        "Entropy": 0.0,
        "LA": 0.0,
        "LD": 0.0,
        "LT": 0.0,
    }


# 来源：[AI生成-人工修改]
def test_size_and_diffusion_reads_lines_before_by_path() -> None:
    """正常：LT 只统计被修改文件的父版本行数。"""
    # Arrange
    changes = [make_change("src/a.py"), make_change("src/b.py")]
    lines_before = {"src/a.py": 4}

    # Act
    result = size_and_diffusion(changes, lines_before)

    # Assert（已复核）
    assert result["LT"] == 4.0


# --------------------------------------------------------------------------- #
# history_features：历史与经验 7 项
# --------------------------------------------------------------------------- #
# 来源：[手写]
def test_history_features_without_history_returns_zeros() -> None:
    """没有历史提交时，7 个历史特征都是 0。"""
    current = make_commit("c1", files=("src/a.py",))

    result = history_features(current, [])

    # Assert（已复核）
    assert result == {
        "FIX": 0.0,
        "NDEV": 0.0,
        "AGE": 0.0,
        "SEXP": 0.0,
        "REXP": 0.0,
        "EXP": 0.0,
        "NUC": 0.0,
    }


# 来源：[AI生成-人工修改]
def test_history_features_counts_experience_and_unique_developers() -> None:
    """正常：同一作者的 EXP/REXP/SEXP、不同作者的 NDEV、改动文件的 NUC。"""
    # Arrange
    current = make_commit("c3", email="me@example.com", files=("src/a.py", "src/b.py"))
    prior = [
        make_commit(
            "c1", email="me@example.com", committed_at=NOW - timedelta(days=10), files=("src/a.py",)
        ),
        make_commit(
            "c2",
            email="other@example.com",
            committed_at=NOW - timedelta(days=5),
            files=("src/b.py",),
        ),
    ]

    # Act
    result = history_features(current, prior)

    # Assert（已复核）
    assert result["EXP"] == 1.0  # 只有 c1 是自己提交的
    assert result["REXP"] == 1.0  # c1 在 90 天窗口内
    assert result["SEXP"] == 1.0  # c1 改过同子系统 src
    assert result["NDEV"] == 2.0  # 两位作者都改过本次涉及的文件
    assert result["NUC"] == 2.0  # 两条历史都改过本次涉及的文件
    assert result["AGE"] > 0.0


# 来源：[AI生成-人工修改]
def test_history_features_rexp_respects_window_boundary() -> None:
    """边界：恰好落在窗口外的历史提交不计入 REXP，但 EXP 仍计入。"""
    # Arrange
    current = make_commit("c2", email="me@example.com")
    prior = [
        make_commit(
            "c1",
            email="me@example.com",
            committed_at=NOW - timedelta(days=REXP_WINDOW_DAYS + 1),
            files=("src/other.py",),
        )
    ]

    # Act
    result = history_features(current, prior)

    # Assert（已复核）
    assert result["EXP"] == 1.0
    assert result["REXP"] == 0.0
    assert result["SEXP"] == 1.0  # 同子系统但窗口外，SEXP 不受窗口限制
    assert result["NUC"] == 0.0  # 没有改到本次涉及的文件


# 来源：[AI生成-人工修改]
def test_history_features_marks_fix_commit() -> None:
    """正常：提交信息含修复关键词时 FIX=1。"""
    # Arrange
    current = make_commit("c1", message="fix: null pointer")

    # Act
    result = history_features(current, [])

    # Assert（已复核）
    assert result["FIX"] == 1.0


# 来源：[AI生成-人工修改]
def test_history_features_age_uses_last_modified_time() -> None:
    """正常：AGE 取本次涉及文件最后一次被修改到现在的平均天数。"""
    # Arrange
    current = make_commit("c2", files=("src/a.py",))
    prior = [
        make_commit("c1", committed_at=NOW - timedelta(days=3), files=("src/a.py",)),
    ]

    # Act
    result = history_features(current, prior)

    # Assert（已复核）
    assert result["AGE"] == pytest.approx(3.0)


# --------------------------------------------------------------------------- #
# 常量表：特征名与列名的映射必须一一对应
# --------------------------------------------------------------------------- #
# 来源：[AI生成-人工修改]
def test_feature_name_tables_are_consistent() -> None:
    """边界：14 维特征名、列名映射的数量与顺序必须一致。"""
    # Arrange / Act
    features = ALL_FEATURES
    columns = FEATURE_TO_COLUMN

    # Assert（已复核）
    assert len(features) == 14
    assert len(SIZE_FEATURES) == 7
    assert len(HISTORY_FEATURES) == 7
    assert set(columns) == set(features)
    assert len(set(columns.values())) == 14


# --------------------------------------------------------------------------- #
# 依赖 GitRepo 的三个入口：用假仓库隔离子进程
# --------------------------------------------------------------------------- #
class FakeRepo:
    """只实现 features 用到的接口，完全隔离 git 子进程。"""

    def __init__(
        self, changes: dict[str, list[FileChange]], parents: dict[str, str | None]
    ) -> None:
        self._changes = changes
        self._parents = parents
        self.batch_requests: list[tuple[str, str]] = []

    def changed_files(self, commit_hash: str) -> list[FileChange]:
        return self._changes[commit_hash]

    def parent(self, commit_hash: str) -> str | None:
        return self._parents[commit_hash]

    def lines_before_many(self, parent: str | None, paths) -> dict[str, int]:
        return dict.fromkeys(paths, 5) if parent else {}

    def line_counts_for_requests(self, requests) -> dict[tuple[str, str], int]:
        self.batch_requests = list(requests)
        return dict.fromkeys(requests, 6)

    def commit_info(self, commit_hash: str) -> CommitInfo:
        return make_commit(
            commit_hash, files=tuple(change.path for change in self._changes[commit_hash])
        )

    def history_before(self, commit_hash: str):
        return []


# 来源：[AI生成-人工修改]
def test_commit_size_and_diffusion_delegates_to_repo() -> None:
    """正常：从假仓库读取变更与父版本行数，返回 7 项规模特征。"""
    # Arrange
    repo = FakeRepo({"c1": [make_change("src/a.py", added=2)]}, {"c1": "p1"})

    # Act
    result = commit_size_and_diffusion(repo, "c1")  # type: ignore[arg-type]

    # Assert（已复核）
    assert result["NF"] == 1.0
    assert result["LA"] == 2.0
    assert result["LT"] == 5.0


# 来源：[AI生成-人工修改]
def test_commit_features_merges_size_and_history() -> None:
    """正常：14 项特征齐全，规模类与历史类都出现在结果中。"""
    # Arrange
    repo = FakeRepo({"c1": [make_change("src/a.py")]}, {"c1": "p1"})

    # Act
    result = commit_features(repo, "c1")  # type: ignore[arg-type]

    # Assert（已复核）
    assert set(result) == set(ALL_FEATURES)


# 来源：[AI生成-人工修改]
def test_commit_features_many_batches_line_requests() -> None:
    """边界：批量计算时把父版本行数请求合并成一次（父提交为 None 时不请求）。"""
    # Arrange
    repo = FakeRepo(
        {"c1": [make_change("src/a.py")], "c2": [make_change("src/b.py")]},
        {"c1": None, "c2": "p2"},
    )

    # Act
    result = commit_features_many(repo, ["c1", "c2"])  # type: ignore[arg-type]

    # Assert（已复核）
    assert set(result) == {"c1", "c2"}
    assert result["c1"]["LT"] == 0.0  # 根提交没有父版本
    assert result["c2"]["LT"] == 6.0
    assert repo.batch_requests == [("p2", "src/b.py")]
