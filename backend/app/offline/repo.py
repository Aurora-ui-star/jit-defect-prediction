"""本地 Git 仓库访问：为特征计算提供文件级变更与历史上下文。

只读仓库，不修改工作区；遍历口径见本变更 design.md 的 D14 / D17。
"""

from __future__ import annotations

import re
import subprocess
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


class GitRepo:
    """以只读方式访问一个本地仓库，供离线分析使用。"""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self._timeline: list[CommitInfo] | None = None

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
        """返回首个父提交；根提交返回 None。"""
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
        """返回一次提交的文件级增删行，按路径升序。"""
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
        if not parent_hash:
            return 0
        try:
            content = self._git("show", f"{parent_hash}:{path}")
        except subprocess.CalledProcessError:
            return 0
        return len(content.splitlines())

    def commit_info(self, commit_hash: str) -> CommitInfo:
        """读取单个提交的作者、时间、信息与变更文件清单。"""
        header = self._git("show", "-s", f"--format={INFO_FORMAT}", commit_hash).strip()
        files = self._git("show", "--name-only", "--format=", commit_hash)
        return _build_info(header, files.splitlines())

    def timeline(self, *, refresh: bool = False) -> list[CommitInfo]:
        """按 first-parent、提交时间升序返回全仓库提交；结果缓存在实例上。"""
        if self._timeline is None or refresh:
            raw = self._git(
                "log",
                "--first-parent",
                "--reverse",
                f"--format={INFO_FORMAT}",
                "--name-only",
            )
            self._timeline = _parse_timeline(raw)
        return self._timeline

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

    def added_line_ranges(self, commit_hash: str) -> dict[str, list[list[int]]]:
        """返回新增行在**新文件侧**的行范围：文件 → [[起始行, 行数], ...]。

        供行级可疑度定位使用（API-09）：只有新增行能在最新代码里高亮，删除行没有
        可指向的目标。根提交没有父提交，改用 `git show` 取全量新增。
        """
        parent = self.parent(commit_hash)
        if parent is None:
            output = self._git("show", "--unified=0", "--format=", commit_hash)
        else:
            output = self._git("diff", "--unified=0", parent, commit_hash)

        ranges: dict[str, list[list[int]]] = {}
        current: str | None = None
        for line in output.splitlines():
            if line.startswith("+++ "):
                target = line[4:].strip()
                current = None if target == "/dev/null" else target.removeprefix("b/")
            elif current is not None and (hunk := _HUNK.match(line)):
                start = int(hunk.group(3))
                count = int(hunk.group(4)) if hunk.group(4) else 1
                if count > 0:
                    ranges.setdefault(current, []).append([start, count])
        return ranges

    def blame(self, rev: str, path: str, start: int, count: int) -> set[str]:
        """返回指定 rev 下某文件 [start, start + count) 行的归属提交哈希集合。"""
        if count <= 0:
            return set()
        try:
            output = self._git("blame", "--line-porcelain", f"-L{start},+{count}", rev, "--", path)
        except subprocess.CalledProcessError:
            return set()
        return {
            match.group(1) for line in output.splitlines() if (match := _BLAME_HEADER.match(line))
        }

    def diff_text(self, commit_hash: str) -> str:
        """返回一次提交的完整补丁文本，供语义特征编码使用（见 D10）。"""
        try:
            return self._git("show", "--patch", "--format=", commit_hash)
        except subprocess.CalledProcessError:
            return ""

    def history_before(self, commit_hash: str) -> list[CommitInfo]:
        """返回该提交在 first-parent 线性历史中的全部祖先（升序，不含自身）。"""
        try:
            hashes = self._git("rev-list", "--first-parent", "--reverse", f"{commit_hash}^").split()
        except subprocess.CalledProcessError:
            return []
        by_hash = {info.hash: info for info in self.timeline()}
        return [by_hash[item] for item in hashes if item in by_hash]


def _build_info(header: str, file_lines: list[str]) -> CommitInfo:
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
    )


def _parse_timeline(raw: str) -> list[CommitInfo]:
    commits: list[CommitInfo] = []
    header: str | None = None
    files: list[str] = []
    for line in raw.splitlines():
        if UNIT in line:
            if header is not None:
                commits.append(_build_info(header, files))
            header, files = line, []
        elif line.strip():
            files.append(line)
    if header is not None:
        commits.append(_build_info(header, files))
    return commits


def _as_int(value: str) -> int:
    """`--numstat` 对二进制文件给出 `-`，按 0 处理。"""
    try:
        return int(value)
    except ValueError:
        return 0
