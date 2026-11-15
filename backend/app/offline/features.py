"""Kamei 14 维变更度量元计算。

规模与分散度 7 项（NS / ND / NF / Entropy / LA / LD / LT）与
历史与经验 7 项（FIX / NDEV / AGE / SEXP / REXP / EXP / NUC）均已实现。
口径见本变更 design.md 的 D14 / D15 / D16 / D17。
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from datetime import timedelta

from app.offline.repo import CommitInfo, FileChange, GitRepo

SIZE_FEATURES: tuple[str, ...] = ("NS", "ND", "NF", "Entropy", "LA", "LD", "LT")
HISTORY_FEATURES: tuple[str, ...] = ("FIX", "NDEV", "AGE", "SEXP", "REXP", "EXP", "NUC")
ALL_FEATURES: tuple[str, ...] = (*SIZE_FEATURES, *HISTORY_FEATURES)

FEATURE_TO_COLUMN: dict[str, str] = {
    "NS": "f1_ns",
    "ND": "f2_nd",
    "NF": "f3_nf",
    "Entropy": "f4_entropy",
    "LA": "f5_la",
    "LD": "f6_ld",
    "LT": "f7_lt",
    "FIX": "f8_fix",
    "NDEV": "f9_ndev",
    "AGE": "f10_age",
    "SEXP": "f11_sexp",
    "REXP": "f12_rexp",
    "EXP": "f13_exp",
    "NUC": "f14_nuc",
}

BUGFIX_KEYWORDS: tuple[str, ...] = (
    "fix",
    "fixes",
    "fixed",
    "bug",
    "bugs",
    "defect",
    "defects",
    "issue",
    "issues",
    "resolve",
    "resolves",
    "resolved",
    "patch",
    "hotfix",
    "error",
    "crash",
    "failure",
    "regression",
)

REXP_WINDOW_DAYS = 90
SECONDS_PER_DAY = 86400.0
_BUGFIX_PATTERN = re.compile(r"\b(?:" + "|".join(BUGFIX_KEYWORDS) + r")\b", re.IGNORECASE)


def dirname_of(path: str) -> str:
    """文件的父目录（统一按 posix 分隔符）；根目录下的文件返回空串。"""
    normalized = path.replace("\\", "/")
    if "/" not in normalized:
        return ""
    return normalized.rsplit("/", 1)[0]


def subsystem_of(path: str) -> str:
    """子系统 = 顶层目录；根目录下的文件归入空串（见 D15）。"""
    parent = dirname_of(path)
    if parent in ("", "."):
        return ""
    return parent.split("/", 1)[0]


def entropy(changes: Sequence[FileChange]) -> float:
    """变更熵：变更行数在文件间的分散程度，以 2 为底（见 D16）。"""
    weights = [change.changed_lines for change in changes if change.changed_lines > 0]
    total = sum(weights)
    if total <= 0:
        return 0.0
    return -sum((weight / total) * math.log2(weight / total) for weight in weights)


def is_bugfix(message: str) -> bool:
    """提交信息是否表明这是缺陷修复（FIX，见 D17）。"""
    return _BUGFIX_PATTERN.search(message) is not None


def size_and_diffusion(
    changes: Sequence[FileChange],
    lines_before: Mapping[str, int],
) -> dict[str, float]:
    """计算规模与分散度 7 项特征（不含历史与经验类）。"""
    return {
        "NS": float(len({subsystem_of(change.path) for change in changes})),
        "ND": float(len({dirname_of(change.path) for change in changes})),
        "NF": float(len(changes)),
        "Entropy": entropy(changes),
        "LA": float(sum(change.added for change in changes)),
        "LD": float(sum(change.deleted for change in changes)),
        "LT": float(sum(lines_before.get(change.path, 0) for change in changes)),
    }


def history_features(
    current: CommitInfo,
    prior: Sequence[CommitInfo],
    *,
    rexp_window_days: int = REXP_WINDOW_DAYS,
) -> dict[str, float]:
    """由本次提交与其历史祖先计算历史与经验 7 项特征（见 D17）。

    `prior` 需按提交时间升序、且不含 `current` 自身。
    """
    touched = set(current.files)
    subsystems = {subsystem_of(path) for path in current.files}

    exp = 0
    sexp = 0
    rexp = 0
    developers: set[str] = set()
    unique_changes = 0
    window_start = current.committed_at - timedelta(days=rexp_window_days)
    last_modified: dict[str, object] = {}

    for past in prior:
        relevant = [path for path in past.files if path in touched]
        if past.email == current.email:
            exp += 1
            if past.committed_at >= window_start:
                rexp += 1
            if any(subsystem_of(path) in subsystems for path in past.files):
                sexp += 1
        if not relevant:
            continue
        unique_changes += 1
        developers.add(past.email)
        for path in relevant:
            previous = last_modified.get(path)
            if previous is None or past.committed_at > previous:  # type: ignore[operator]
                last_modified[path] = past.committed_at

    ages = [
        (current.committed_at - last_modified[path]).total_seconds() / SECONDS_PER_DAY
        for path in current.files
        if path in last_modified
    ]

    return {
        "FIX": 1.0 if is_bugfix(current.message) else 0.0,
        "NDEV": float(len(developers)),
        "AGE": float(sum(ages) / len(ages)) if ages else 0.0,
        "SEXP": float(sexp),
        "REXP": float(rexp),
        "EXP": float(exp),
        "NUC": float(unique_changes),
    }


def commit_size_and_diffusion(repo: GitRepo, commit_hash: str) -> dict[str, float]:
    """从本地仓库读取一次提交，计算规模与分散度 7 项特征。

    `LT` 用一次 `git cat-file --batch` 批量读取所有被修改文件的父版本行数。
    """
    changes = repo.changed_files(commit_hash)
    parent = repo.parent(commit_hash)
    lines_before = repo.lines_before_many(parent, [change.path for change in changes])
    return size_and_diffusion(changes, lines_before)


def commit_features(repo: GitRepo, commit_hash: str) -> dict[str, float]:
    """从本地仓库读取一次提交，计算全部 14 项 Kamei 特征。"""
    features = commit_size_and_diffusion(repo, commit_hash)
    features.update(
        history_features(repo.commit_info(commit_hash), repo.history_before(commit_hash))
    )
    return features


def commit_features_many(
    repo: GitRepo, commit_hashes: Sequence[str]
) -> dict[str, dict[str, float]]:
    """批量计算多条提交的 Kamei 特征。

    规模特征中的 LT 需要读取每条提交父版本的文件内容；逐提交调用
    ``git cat-file`` 会产生大量子进程。这里把所有父版本请求合并为一次
    ``git cat-file --batch``，其余历史特征仍复用内存时间线。
    """
    changes_by_hash = {
        commit_hash: repo.changed_files(commit_hash) for commit_hash in commit_hashes
    }
    parents = {commit_hash: repo.parent(commit_hash) for commit_hash in commit_hashes}
    requests = {
        (parents[commit_hash], change.path)
        for commit_hash, changes in changes_by_hash.items()
        if parents[commit_hash] is not None
        for change in changes
    }
    line_counts = repo.line_counts_for_requests(sorted(requests))

    result: dict[str, dict[str, float]] = {}
    for commit_hash, changes in changes_by_hash.items():
        parent = parents[commit_hash]
        lines_before = {
            change.path: line_counts.get((parent, change.path), 0) if parent else 0
            for change in changes
        }
        features = size_and_diffusion(changes, lines_before)
        features.update(
            history_features(repo.commit_info(commit_hash), repo.history_before(commit_hash))
        )
        result[commit_hash] = features
    return result
