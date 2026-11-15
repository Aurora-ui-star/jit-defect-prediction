"""本地 Git 仓库访问：为特征计算提供文件级变更与历史上下文。

只读仓库，不修改工作区；遍历口径见 add-kamei-features 的 D14 / D17。

性能约定（见 optimize-offline-performance）：
- 时间线用**一次** `git log --numstat` 拿全量提交与文件级增删行，`changed_files()`
  优先读缓存，不再逐提交起进程；
- `lines_before_many()` 用一次 `git cat-file --batch` 批量读取文件内容；
- `history_before()` / `commit_info()` 走缓存索引，去掉每提交的 `rev-list` 与重复 `show`。
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

UNIT = "\x1f"
INFO_FORMAT = f"%H{UNIT}%an{UNIT}%ae{UNIT}%at{UNIT}%s"
_HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
_BLAME_HEADER = re.compile(r"^([0-9a-f]{40}) ")


@dataclass(frozen=True)
class FileChange:
    """某个文件在一次提交中的变更量。"""

    path: str
    added: int
    deleted: int

    @property
    def changed_lines(self) -> int:
        """该文件的变更行数（新增 + 删除）。"""
        return self.added + self.deleted


@dataclass(frozen=True)
class CommitInfo:
    """一次提交的元信息与变更文件清单。"""

    hash: str
    author: str
    email: str
    committed_at: datetime
    message: str
    files: tuple[str, ...]
    changes: tuple[FileChange, ...] = ()


class GitRepo:
    """以只读方式访问一个本地仓库，供离线分析使用。"""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._timeline: list[CommitInfo] | None = None
        self._by_hash: dict[str, CommitInfo] | None = None
        self._index: dict[str, int] | None = None

    def _git(self, *args: str) -> str:
        result = subprocess.run(
            ["git", "-C", str(self.path), "-c", "core.quotepath=false", *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
        )
        return result.stdout

    def parent(self, commit_hash: str) -> str | None:
        """返回首个父提交；根提交返回 None。

        first-parent 时间线已建好时直接从索引取（主线上的第 i 个提交，其首个父提交
        就是第 i-1 个），省掉每提交一次 `git rev-parse`。
        """
        if self._index is not None and self._timeline is not None:
            position = self._index.get(commit_hash)
            if position is not None:
                return self._timeline[position - 1].hash if position > 0 else None
        try:
            return self._git("rev-parse", f"{commit_hash}^").strip()
        except subprocess.CalledProcessError:
            return None

    def current_branch(self) -> str | None:
        """返回当前检出的分支名；处于游离 HEAD 或读取失败时返回 None。

        克隆后即为远端默认分支，因此这里的结果可直接作为仓库的默认分支落库。
        """
        try:
            return self._git("symbolic-ref", "--short", "HEAD").strip() or None
        except subprocess.CalledProcessError:
            return None

    def changed_files(self, commit_hash: str) -> list[FileChange]:
        """返回一次提交的文件级增删行，按路径升序。

        时间线已建好时直接读缓存（零进程），否则回落到一次 `git show --numstat`。
        """
        cached = self._by_hash.get(commit_hash) if self._by_hash is not None else None
        if cached is not None:
            return list(cached.changes)
        output = self._git("show", "--numstat", "--format=", commit_hash)
        changes: list[FileChange] = []
        for line in output.splitlines():
            parts = line.split("\t")
            if len(parts) != 3:
                continue
            added, deleted, path = parts
            changes.append(FileChange(path=path, added=_as_int(added), deleted=_as_int(deleted)))
        return sorted(changes, key=lambda change: change.path)

    def lines_before(self, parent_hash: str | None, path: str) -> int:
        """返回某文件在指定父提交下的行数；不存在或不可读时返回 0。"""
        return self.lines_before_many(parent_hash, [path]).get(path, 0)

    def lines_before_many(self, parent_hash: str | None, paths: Sequence[str]) -> dict[str, int]:
        """批量返回多个文件在指定父提交下的行数（一次 `git cat-file --batch`）。"""
        if not parent_hash or not paths:
            return {}
        spec = "".join(f"{parent_hash}:{path}\n" for path in paths).encode("utf-8")
        try:
            result = subprocess.run(
                ["git", "-C", str(self.path), "cat-file", "--batch"],
                input=spec,
                capture_output=True,
                check=True,
            )
        except subprocess.CalledProcessError:
            return dict.fromkeys(paths, 0)
        return _parse_cat_file_output(result.stdout, paths)

    def diff_text(self, commit_hash: str) -> str:
        """返回一次提交的完整补丁文本，供语义特征编码使用（见 D10）。"""
        try:
            return self._git("show", "--patch", "--format=", commit_hash)
        except subprocess.CalledProcessError:
            return ""

    def commit_info(self, commit_hash: str) -> CommitInfo:
        """读取单个提交的作者、时间、信息与变更文件清单。

        时间线已建好时直接读缓存，否则回落到两次 git 调用。
        """
        cached = self._by_hash.get(commit_hash) if self._by_hash is not None else None
        if cached is not None:
            return cached
        header = self._git("show", "-s", f"--format={INFO_FORMAT}", commit_hash).strip()
        files = self._git("show", "--name-only", "--format=", commit_hash)
        return _build_info(header, files.splitlines(), [])

    def timeline(self, *, refresh: bool = False) -> list[CommitInfo]:
        """按 first-parent、提交时间升序返回全仓库提交；结果缓存在实例上。

        一次 `git log --numstat` 同时拿到提交元信息与文件级增删行。
        """
        if self._timeline is None or refresh:
            raw = self._git(
                "log",
                "--first-parent",
                "--reverse",
                f"--format={INFO_FORMAT}",
                "--numstat",
            )
            self._timeline = _parse_timeline(raw)
            self._by_hash = {info.hash: info for info in self._timeline}
            self._index = {info.hash: index for index, info in enumerate(self._timeline)}
        return self._timeline

    def history_before(self, commit_hash: str) -> list[CommitInfo]:
        """返回该提交在 first-parent 线性历史中的全部祖先（升序，不含自身）。"""
        timeline = self.timeline()
        assert self._index is not None
        position = self._index.get(commit_hash)
        if position is not None:
            return timeline[:position]
        # 不在主线上（例如被合并分支的提交）：回落到 rev-list 再按哈希映射
        try:
            hashes = self._git("rev-list", "--first-parent", "--reverse", f"{commit_hash}^").split()
        except subprocess.CalledProcessError:
            return []
        by_hash = self._by_hash or {}
        return [by_hash[item] for item in hashes if item in by_hash]

    def commit_hash_at(self, commit_hash: str) -> str | None:
        """返回该提交在主线（first-parent 时间线）上的位置；不在主线上时为 None。"""
        self.timeline()
        assert self._index is not None
        return commit_hash if commit_hash in self._index else None

    def changed_line_ranges(self, commit_hash: str) -> dict[str, list[tuple[int, int]]]:
        """返回父提交侧的变更行范围：文件 → [(起始行, 行数)]。

        纯新增的 hunk 在旧侧行数为 0，不参与 SZZ 回溯（见 D19）。
        """
        parent = self.parent(commit_hash)
        if parent is None:
            return {}
        output = self._git("diff", "--unified=0", parent, commit_hash)
        ranges: dict[str, list[tuple[int, int]]] = {}
        current: str | None = None
        for line in output.splitlines():
            if line.startswith("+++ "):
                target = line[4:].strip()
                current = None if target == "/dev/null" else target.removeprefix("b/")
            elif current is not None and (hunk := _HUNK.match(line)):
                count = int(hunk.group(2)) if hunk.group(2) else 1
                if count > 0:
                    ranges.setdefault(current, []).append((int(hunk.group(1)), count))
        return ranges

    def diff_snapshot(
        self, commit_hash: str
    ) -> tuple[dict[str, list[list[int]]], dict[str, list[dict]]]:
        """一次解析同时得到「新增行范围」与「文件 diff 行」（B6）。

        - 新增行范围：文件 → [[起始行, 行数], ...]，供行级定位使用；
        - diff 行：文件 → [{line, type, content, in_change}]，供源码展示与高亮。

        根提交没有父提交，改用 `git show` 取全量新增。只保留统一 diff 的 3 行上下文。
        """
        parent = self.parent(commit_hash)
        if parent is None:
            output = self._git("show", "--unified=3", "--format=", commit_hash)
        else:
            output = self._git("diff", "--unified=3", parent, commit_hash)

        ranges: dict[str, list[list[int]]] = {}
        files: dict[str, list[dict]] = {}
        current: str | None = None
        old_path: str | None = None
        in_file = False
        in_hunk = False
        old_line = new_line = 0

        for line in output.splitlines():
            if line.startswith("diff --git "):
                in_file = True
                in_hunk = False
                old_path = None
                continue
            if in_file and not in_hunk and line.startswith("--- "):
                old_path = line[4:].strip().removeprefix("a/")
                continue
            if in_file and not in_hunk and line.startswith("+++ "):
                target = line[4:].strip()
                current = old_path if target == "/dev/null" else target.removeprefix("b/")
                if current is not None:
                    files.setdefault(current, [])
                    ranges.setdefault(current, [])
                continue
            if in_file and (hunk := _HUNK.match(line)):
                old_line = int(hunk.group(1))
                new_line = int(hunk.group(3))
                in_hunk = True
                continue
            if not in_hunk or current is None:
                continue

            if line.startswith("+"):
                files[current].append(
                    {"line": new_line, "type": "add", "content": line[1:], "in_change": True}
                )
                spans = ranges[current]
                if spans and spans[-1][0] + spans[-1][1] == new_line:
                    spans[-1][1] += 1
                else:
                    spans.append([new_line, 1])
                new_line += 1
            elif line.startswith("-"):
                files[current].append(
                    {"line": old_line, "type": "del", "content": line[1:], "in_change": True}
                )
                old_line += 1
            elif line.startswith(" "):
                files[current].append(
                    {
                        "line": new_line,
                        "type": "context",
                        "content": line[1:],
                        "in_change": False,
                    }
                )
                new_line += 1
                old_line += 1
            # "\ No newline at end of file" 等元信息行直接跳过

        return ranges, files

    def head(self, ref: str = "HEAD") -> str:
        """返回指定引用（默认 HEAD）的提交哈希；供定时同步判断是否有新提交。"""
        return self._git("rev-parse", ref).strip()

    def added_line_ranges(self, commit_hash: str) -> dict[str, list[list[int]]]:
        """返回新增行在**新文件侧**的行范围（行级定位用）。

        委托给 `diff_snapshot`，避免两套解析口径产生偏差。
        """
        return self.diff_snapshot(commit_hash)[0]

    def blame(self, rev: str, path: str, start: int, count: int) -> set[str]:
        """返回指定 rev 下某文件 [start, start + count) 行的归属提交哈希集合。"""
        if count <= 0:
            return set()
        try:
            # --incremental 只输出必要的归属信息，避免 --line-porcelain 为每一行
            # 重复输出作者、时间、文件名等元数据。
            output = self._git("blame", "--incremental", f"-L{start},+{count}", rev, "--", path)
        except subprocess.CalledProcessError:
            return set()
        return {
            match.group(1) for line in output.splitlines() if (match := _BLAME_HEADER.match(line))
        }

    def line_counts_for_requests(
        self, requests: Sequence[tuple[str | None, str]]
    ) -> dict[tuple[str, str], int]:
        """批量读取多个 ``(parent, path)`` 的文件行数。

        特征阶段要为每条提交读取多个父版本文件的 LT；逐提交调用 ``cat-file``
        会产生上千次子进程。这里把请求合并成一次 ``git cat-file --batch``。
        """
        valid = [(rev, path) for rev, path in requests if rev]
        if not valid:
            return {}
        spec = "".join(f"{rev}:{path}\n" for rev, path in valid).encode("utf-8")
        try:
            result = subprocess.run(
                ["git", "-C", str(self.path), "cat-file", "--batch"],
                input=spec,
                capture_output=True,
                check=True,
            )
        except subprocess.CalledProcessError:
            return {}
        return _parse_cat_file_requests(result.stdout, valid)


def _build_info(
    header: str,
    file_lines: Sequence[str],
    changes: Sequence[FileChange],
) -> CommitInfo:
    parts = header.split(UNIT, 4)
    while len(parts) < 5:
        parts.append("")
    return CommitInfo(
        hash=parts[0],
        author=parts[1],
        email=parts[2],
        committed_at=datetime.fromtimestamp(int(parts[3]), tz=UTC),
        message=parts[4],
        files=tuple(sorted(line.strip() for line in file_lines if line.strip())),
        changes=tuple(sorted(changes, key=lambda change: change.path)),
    )


def _parse_timeline(raw: str) -> list[CommitInfo]:
    commits: list[CommitInfo] = []
    header: str | None = None
    files: list[str] = []
    changes: list[FileChange] = []
    for line in raw.splitlines():
        if UNIT in line:
            if header is not None:
                commits.append(_build_info(header, files, changes))
            header, files, changes = line, [], []
        elif line.strip():
            if "\t" in line:
                added, deleted, path = line.split("\t", 2)
                changes.append(
                    FileChange(path=path, added=_as_int(added), deleted=_as_int(deleted))
                )
                files.append(path)
            else:
                files.append(line)
    if header is not None:
        commits.append(_build_info(header, files, changes))
    return commits


def _parse_cat_file_output(data: bytes, paths: Sequence[str]) -> dict[str, int]:
    """解析 `git cat-file --batch` 的输出，返回「路径 → 行数」。"""
    counts: dict[str, int] = {}
    position = 0
    for path in paths:
        newline = data.find(b"\n", position)
        if newline < 0:
            counts[path] = 0
            continue
        header = data[position:newline].decode("utf-8", "replace").split()
        position = newline + 1
        if len(header) == 3 and header[1] == "blob":
            try:
                size = int(header[2])
            except ValueError:
                counts[path] = 0
                continue
            blob = data[position : position + size]
            position += size + 1  # 内容之后跟一个换行
            counts[path] = blob.count(b"\n") + (0 if blob.endswith(b"\n") or not blob else 1)
        else:
            counts[path] = 0
    return counts


def _parse_cat_file_requests(
    data: bytes, requests: Sequence[tuple[str, str]]
) -> dict[tuple[str, str], int]:
    """解析批量 ``cat-file`` 输出，按 ``(parent, path)`` 返回行数。"""
    counts: dict[tuple[str, str], int] = {}
    position = 0
    for rev, path in requests:
        key = (rev, path)
        newline = data.find(b"\n", position)
        if newline < 0:
            counts[key] = 0
            continue
        header = data[position:newline].decode("utf-8", "replace").split()
        position = newline + 1
        if len(header) == 3 and header[1] == "blob":
            try:
                size = int(header[2])
            except ValueError:
                counts[key] = 0
                continue
            blob = data[position : position + size]
            position += size + 1
            counts[key] = blob.count(b"\n") + (0 if blob.endswith(b"\n") or not blob else 1)
        else:
            counts[key] = 0
    return counts


def _as_int(value: str) -> int:
    """`--numstat` 对二进制文件给出 `-`，按 0 处理。"""
    try:
        return int(value)
    except ValueError:
        return 0
