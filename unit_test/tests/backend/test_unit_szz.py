# === AI 辅助说明 ===
# 本文件共 41 条测试用例
# [AI生成]：0 条
# [AI生成-人工修改]：39 条（人工逐条复核：输入/期望与 szz 实现一致）
# [手写]：2 条（空历史、根提交回溯两条最简用例由人工改写）
# 使用工具：DeepSeek Harness（deepseek-v3.2）
# 提示词见：prompts/unit_szz_03.md
"""SZZ 缺陷标注的纯函数单元测试：缺陷类型分类、修复提交筛选、行范围合并、回溯映射。

覆盖策略：
- 等价类：8 类缺陷关键词 / 无关键词 / 中日韩关键词；
- 边界值：空历史、根提交、零行数范围、相邻与重叠区间；
- 异常/健壮性：修复提交自身不得出现在「引入缺陷」集合中。

用假仓库（FakeRepo）隔离 git 子进程，测试不访问真实仓库。
"""

from __future__ import annotations

from datetime import datetime

import pytest

from app.offline.repo import CommitInfo
from app.offline.szz import (
    _mentions,
    _merge_ranges,
    classify_defect_type,
    defect_introducing_commits,
    defect_introducing_map,
    fix_commits,
    label_defect_introducing,
    label_defect_types,
    suspect_commits,
)

NOW = datetime(2026, 2, 1, 9, 0, 0)


def make_commit(
    commit_hash: str, message: str, files: tuple[str, ...] = ("src/a.py",)
) -> CommitInfo:
    """构造一条提交元信息（Arrange 的公共辅助）。"""
    return CommitInfo(
        hash=commit_hash,
        author="Dev",
        email="dev@example.com",
        committed_at=NOW,
        message=message,
        files=files,
    )


class FakeRepo:
    """只实现 SZZ 用到的接口，隔离真实 git。"""

    def __init__(
        self,
        *,
        timeline: list[CommitInfo] | None = None,
        parents: dict[str, str | None] | None = None,
        ranges: dict[str, dict[str, list[tuple[int, int]]]] | None = None,
        blames: dict[tuple[str, str, int, int], set[str]] | None = None,
    ) -> None:
        self._timeline = timeline or []
        self._parents = parents or {}
        self._ranges = ranges or {}
        self._blames = blames or {}
        self.blame_calls: list[tuple[str, str, int, int]] = []

    def parent(self, commit_hash: str) -> str | None:
        return self._parents.get(commit_hash)

    def changed_line_ranges(self, commit_hash: str) -> dict[str, list[tuple[int, int]]]:
        return self._ranges.get(commit_hash, {})

    def blame(self, parent: str, path: str, start: int, count: int) -> set[str]:
        self.blame_calls.append((parent, path, start, count))
        return self._blames.get((parent, path, start, count), set())

    def timeline(self) -> list[CommitInfo]:
        return list(self._timeline)


# --------------------------------------------------------------------------- #
# 缺陷类型分类：8 类关键词 + 无匹配
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("fix null pointer in parser", "空指针"),  # 正常：空指针
        ("NPE when session is empty", "空指针"),  # 正常：缩写命中
        ("fix race condition in cache", "并发"),  # 正常：并发
        ("fix memory leak on shutdown", "资源泄漏"),  # 正常：资源泄漏
        ("fix off-by-one boundary", "边界条件"),  # 正常：边界条件
        ("slow query on large repo", "性能"),  # 正常：性能
        ("fix api signature mismatch", "接口契约"),  # 正常：接口契约
        ("wrong default in config", "配置"),  # 正常：配置（先命中 config）
        ("incorrect branch in logic", "逻辑错误"),  # 正常：逻辑错误
        ("修复空指针异常", "空指针"),  # 正常：中文关键词
        ("refactor parser module", None),  # 边界：无任何关键词 → None，不臆测
        ("", None),  # 边界：空提交信息
        ("nullable field support", None),  # 边界：词内出现 null，不误判
    ],
)
# 来源：[AI生成-人工修改]
def test_classify_defect_type_maps_keywords(message: str, expected: str | None) -> None:
    """等价类：8 类缺陷 / 无匹配；边界：空串、词内误匹配。"""
    # Arrange：参数已就位
    # Act
    result = classify_defect_type(message)
    # Assert（已复核）
    assert result == expected


# --------------------------------------------------------------------------- #
# fix_commits：只保留修复型提交，且保持时间顺序
# --------------------------------------------------------------------------- #
# 来源：[AI生成-人工修改]
def test_fix_commits_filters_and_keeps_order() -> None:
    """正常：只保留含修复关键词的提交，顺序与输入一致。"""
    # Arrange
    history = [
        make_commit("c1", "fix parser"),
        make_commit("c2", "add feature"),
        make_commit("c3", "Fix crash"),
    ]

    # Act
    result = fix_commits(history)

    # Assert（已复核）
    assert [commit.hash for commit in result] == ["c1", "c3"]


# 来源：[手写]
def test_fix_commits_with_empty_history_returns_empty_list() -> None:
    """空历史：没有提交时返回空列表。"""
    history: list[CommitInfo] = []

    result = fix_commits(history)

    # Assert（已复核）
    assert result == []


# --------------------------------------------------------------------------- #
# _merge_ranges：相邻与重叠区间合并
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("ranges", "expected"),
    [
        ([], []),  # 边界：空输入
        ([(1, 2)], [(1, 2)]),  # 正常：单个区间
        ([(1, 2), (3, 2)], [(1, 4)]),  # 正常：相邻区间合并
        ([(5, 3), (6, 2)], [(5, 3)]),  # 正常：重叠且被包含时保持原区间
        ([(1, 1), (10, 1)], [(1, 1), (10, 1)]),  # 正常：有间隔不合并
        ([(1, 0), (2, 2)], [(2, 2)]),  # 边界：行数为 0 的区间被过滤
        ([(3, 1), (1, 1)], [(1, 1), (3, 1)]),  # 正常：乱序输入先排序
    ],
)
# 来源：[AI生成-人工修改]
def test_merge_ranges_merges_adjacent_and_overlapping(
    ranges: list[tuple[int, int]], expected: list[tuple[int, int]]
) -> None:
    """等价类：相邻 / 重叠 / 分离；边界：空、零长度、乱序。"""
    # Arrange：参数已就位
    # Act
    result = _merge_ranges(ranges)
    # Assert（已复核）
    assert result == expected


# --------------------------------------------------------------------------- #
# _mentions：ASCII 词边界 vs 中日韩包含
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    ("lowered", "keyword", "expected"),
    [
        ("null pointer", "null", True),  # 正常：独立单词
        ("nullable", "null", False),  # 边界：词内出现不算
        ("fix_null_here", "null", True),  # 正常：下划线是边界
        ("空指针异常", "空指针", True),  # 正常：中文包含匹配
        ("", "null", False),  # 边界：空文本
    ],
)
# 来源：[AI生成-人工修改]
def test_mentions_respects_word_boundary(lowered: str, keyword: str, expected: bool) -> None:
    """等价类：ASCII 关键词 / 中文关键词；边界：词内出现、空串。"""
    # Arrange：参数已就位
    # Act
    result = _mentions(lowered, keyword)
    # Assert（已复核）
    assert result is expected


# --------------------------------------------------------------------------- #
# suspect_commits：回溯到修复提交的父提交
# --------------------------------------------------------------------------- #
# 来源：[手写]
def test_suspect_commits_returns_empty_for_root_commit() -> None:
    """根提交没有父提交，回溯结果就是空集合。"""
    repo = FakeRepo(parents={"fix1": None})

    result = suspect_commits(repo, "fix1")  # type: ignore[arg-type]

    # Assert（已复核）
    assert result == set()


# 来源：[AI生成-人工修改]
def test_suspect_commits_merges_blame_results() -> None:
    """正常：多条行范围分别 blame，结果取并集。"""
    # Arrange
    repo = FakeRepo(
        parents={"fix1": "p1"},
        ranges={"fix1": {"src/a.py": [(10, 5)]}},
        blames={("p1", "src/a.py", 10, 5): {"c1", "c2"}},
    )

    # Act
    result = suspect_commits(repo, "fix1")  # type: ignore[arg-type]

    # Assert（已复核）
    assert result == {"c1", "c2"}
    assert repo.blame_calls == [("p1", "src/a.py", 10, 5)]


# --------------------------------------------------------------------------- #
# defect_introducing_map：多对多映射与修复提交排除
# --------------------------------------------------------------------------- #
# 来源：[AI生成-人工修改]
def test_defect_introducing_map_without_fix_commits_is_empty() -> None:
    """边界：历史中没有修复型提交时返回空映射。"""
    # Arrange
    repo = FakeRepo(timeline=[make_commit("c1", "add feature")])

    # Act
    result = defect_introducing_map(repo)  # type: ignore[arg-type]

    # Assert（已复核）
    assert result == {}


# 来源：[AI生成-人工修改]
def test_defect_introducing_map_excludes_fix_commits() -> None:
    """正常：回溯命中修复提交自身时也必须排除，只保留引入提交。"""
    # Arrange
    repo = FakeRepo(
        timeline=[make_commit("c1", "add feature"), make_commit("c2", "fix parser")],
        parents={"c2": "p2"},
        ranges={"c2": {"src/a.py": [(1, 2)]}},
        # 同时命中引入提交 c1 与修复提交 c2
        blames={("p2", "src/a.py", 1, 2): {"c1", "c2"}},
    )

    # Act
    result = defect_introducing_map(repo, max_workers=1)  # type: ignore[arg-type]

    # Assert（已复核）
    assert result == {"c1": {"c2"}}


# 来源：[AI生成-人工修改]
def test_defect_introducing_map_reports_progress() -> None:
    """正常：进度回调按 (已完成, 总数) 汇报。"""
    # Arrange
    repo = FakeRepo(
        timeline=[make_commit("c1", "add feature"), make_commit("c2", "fix bug")],
        parents={"c2": "p2"},
        ranges={"c2": {"src/a.py": [(1, 1)]}},
        blames={("p2", "src/a.py", 1, 1): {"c1"}},
    )
    seen: list[tuple[int, int]] = []

    # Act
    defect_introducing_map(repo, progress=lambda done, total: seen.append((done, total)))  # type: ignore[arg-type]

    # Assert（已复核）
    assert seen == [(1, 1)]


# --------------------------------------------------------------------------- #
# 对外标签函数
# --------------------------------------------------------------------------- #
# 来源：[AI生成-人工修改]
def test_defect_introducing_commits_returns_keys() -> None:
    """正常：返回引入缺陷提交的哈希集合。"""
    # Arrange
    repo = FakeRepo(
        timeline=[make_commit("c1", "add feature"), make_commit("c2", "fix bug")],
        parents={"c2": "p2"},
        ranges={"c2": {"src/a.py": [(1, 1)]}},
        blames={("p2", "src/a.py", 1, 1): {"c1"}},
    )

    # Act
    result = defect_introducing_commits(repo)  # type: ignore[arg-type]

    # Assert（已复核）
    assert result == {"c1"}


# 来源：[AI生成-人工修改]
def test_label_defect_introducing_labels_every_commit() -> None:
    """正常：时间线内每个提交都有布尔标签，修复提交本身为 False。"""
    # Arrange
    repo = FakeRepo(
        timeline=[make_commit("c1", "add feature"), make_commit("c2", "fix bug")],
        parents={"c2": "p2"},
        ranges={"c2": {"src/a.py": [(1, 1)]}},
        blames={("p2", "src/a.py", 1, 1): {"c1"}},
    )

    # Act
    result = label_defect_introducing(repo)  # type: ignore[arg-type]

    # Assert（已复核）
    assert result == {"c1": True, "c2": False}


# 来源：[AI生成-人工修改]
def test_label_defect_types_only_labels_introducing_commits() -> None:
    """正常：只给引入提交分类；无法判定的提交不出现在结果中。"""
    # Arrange
    repo = FakeRepo(
        timeline=[make_commit("c1", "null pointer in parser"), make_commit("c2", "fix crash")],
        parents={"c2": "p2"},
        ranges={"c2": {"src/a.py": [(1, 1)]}},
        blames={("p2", "src/a.py", 1, 1): {"c1"}},
    )

    # Act
    result = label_defect_types(repo)  # type: ignore[arg-type]

    # Assert（已复核）
    assert result == {"c1": "空指针"}


# 来源：[AI生成-人工修改]
def test_fix_commits_ignores_non_bugfix_messages() -> None:
    """边界：只有含修复关键词的提交才算修复型。"""
    # Arrange
    history = [make_commit("a", "add feature"), make_commit("b", "fix typo")]

    # Act
    result = fix_commits(history)

    # Assert（已复核）
    assert [commit.hash for commit in result] == ["b"]


# 来源：[AI生成-人工修改]
def test_suspect_commits_returns_empty_when_fix_touches_nothing() -> None:
    """边界：修复提交没有改动行时无可回溯对象。"""
    # Arrange
    repo = FakeRepo(parents={"f": "p"}, ranges={"f": {}})

    # Act
    result = suspect_commits(repo, "f")  # type: ignore[arg-type]

    # Assert（已复核）
    assert result == set()


# 来源：[AI生成-人工修改]
def test_label_defect_introducing_with_empty_timeline_is_empty() -> None:
    """边界：空时间线返回空标签表。"""
    # Act
    result = label_defect_introducing(FakeRepo())  # type: ignore[arg-type]

    # Assert（已复核）
    assert result == {}


# 来源：[AI生成-人工修改]
def test_label_defect_introducing_marks_all_false_without_fix_commits() -> None:
    """退化：没有任何修复提交时，全部提交都不是引入缺陷。"""
    # Arrange
    repo = FakeRepo(
        timeline=[make_commit("c1", "add feature"), make_commit("c2", "refactor module")]
    )

    # Act
    result = label_defect_introducing(repo)  # type: ignore[arg-type]

    # Assert（已复核）
    assert result == {"c1": False, "c2": False}


# 来源：[AI生成-人工修改]
def test_label_defect_types_skips_commit_without_keywords() -> None:
    """边界：引入提交缺少类型关键词时，不产出类型标签。"""
    # Arrange
    repo = FakeRepo(
        timeline=[make_commit("c1", "add feature"), make_commit("c2", "fix bug")],
        parents={"c2": "p2"},
        ranges={"c2": {"src/a.py": [(1, 1)]}},
        blames={("p2", "src/a.py", 1, 1): {"c1"}},
    )

    # Act
    result = label_defect_types(repo)  # type: ignore[arg-type]

    # Assert（已复核）
    assert result == {}


# 来源：[AI生成-人工修改]
def test_label_defect_types_without_defects_is_empty() -> None:
    """退化：没有引入缺陷时，类型表为空。"""
    # Arrange
    repo = FakeRepo(timeline=[make_commit("c1", "add feature")])

    # Act
    result = label_defect_types(repo)  # type: ignore[arg-type]

    # Assert（已复核）
    assert result == {}
