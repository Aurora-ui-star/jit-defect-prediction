"""把提交的变更文件路径归一化为「模块」（任务 7.10）。

口径：模块取文件路径的第一段目录。

- `core/src/A.java` → `core`
- `README.md`（仓库根目录文件）→ `(root)`
- 空路径 / 纯空白 → 不产生模块

该规则在解析阶段执行一次并把结果落到 `commit.modules`，在线聚合直接按存储值分组，
不再重复解析路径；规则变化时需要重新分析仓库。
"""

from __future__ import annotations

from collections.abc import Iterable

#: 仓库根目录文件的模块名。用固定占位符而不是空串，避免与「无模块」混淆。
ROOT_MODULE = "(root)"


def module_of(path: str) -> str:
    """返回单个文件路径所属的模块；根目录文件返回 `ROOT_MODULE`。"""
    normalized = path.strip().removeprefix("./").strip("/")
    if not normalized:
        return ROOT_MODULE
    head, sep, _ = normalized.partition("/")
    return head if sep else ROOT_MODULE


def modules_of(paths: Iterable[str]) -> list[str]:
    """返回一组变更文件路径涉及的模块，去重后按字典序排序。"""
    return sorted({module_of(path) for path in paths if path and path.strip()})
