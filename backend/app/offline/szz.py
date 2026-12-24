"""SZZ 缺陷标注：由修复型提交回溯定位引入缺陷的提交，并标注缺陷类型。

口径见本变更 design.md 的 D18 / D19。
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed

from app.offline.features import is_bugfix
from app.offline.repo import CommitInfo, GitRepo

DEFECT_TYPE_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("空指针", ("null", "npe", "nil", "nullpointer", "空指针")),
    ("并发", ("race", "deadlock", "concurrent", "thread", "lock", "并发", "死锁")),
    ("资源泄漏", ("leak", "resource", "usestrictly", "泄漏")),
    ("边界条件", ("boundary", "overflow", "underflow", "off-by-one", "range", "边界")),
    ("性能", ("performance", "slow", "timeout", "latency", "性能")),
    ("接口契约", ("api", "contract", "signature", "interface", "接口")),
    ("配置", ("config", "property", "setting", "environment", "配置")),
    ("逻辑错误", ("logic", "incorrect", "wrong", "invalid", "逻辑")),
)


def classify_defect_type(message: str) -> str | None:
    """按提交信息判定缺陷类型；无法判定时返回 None，不臆测（3.10）。"""
    lowered = message.lower()
    for defect_type, keywords in DEFECT_TYPE_KEYWORDS:
        if any(_mentions(lowered, keyword) for keyword in keywords):
            return defect_type
    return None


def fix_commits(history: Sequence[CommitInfo]) -> list[CommitInfo]:
    """按提交时间升序返回修复型提交（D18）。"""
    return [commit for commit in history if is_bugfix(commit.message)]


def suspect_commits(repo: GitRepo, fix_hash: str) -> set[str]:
    """回溯一次修复型提交，返回候选的「引入缺陷」提交集合（D19 步骤 1~3）。"""
    parent = repo.parent(fix_hash)
    if parent is None:
        return set()
    suspects: set[str] = set()
    for path, ranges in repo.changed_line_ranges(fix_hash).items():
        for start, count in _merge_ranges(ranges):
            suspects |= repo.blame(parent, path, start, count)
    return suspects


def _merge_ranges(ranges: Sequence[tuple[int, int]]) -> list[tuple[int, int]]:
    """合并相邻/重叠行范围，减少 ``git blame -L`` 的调用次数。"""
    merged: list[tuple[int, int]] = []
    for start, count in sorted((start, count) for start, count in ranges if count > 0):
        end = start + count
        if merged and start <= merged[-1][0] + merged[-1][1]:
            previous_start, previous_count = merged[-1]
            merged[-1] = (
                previous_start,
                max(end, previous_start + previous_count) - previous_start,
            )
        else:
            merged.append((start, count))
    return merged


def defect_introducing_map(
    repo: GitRepo,
    *,
    progress: Callable[[int, int], None] | None = None,
    max_workers: int = 4,
    limit: int | None = None,
) -> dict[str, set[str]]:
    """返回「引入缺陷的提交 → 回溯到它的修复提交哈希集合」（D19 步骤 4~5）。

    同时保留多对多关系：一个引入提交可能被多个修复提交回溯到，溯源接口需要完整链路。

    `limit` 非空时只回溯最近 `limit` 个提交（分析窗口）内的修复型提交：blame 只会指向
    修复提交父提交及其祖先，窗口外的修复不可能回溯到窗口内的提交，对它们回溯纯属
    重复劳动（ActiveMQ 全历史 5656 个修复提交 vs 窗口内 280 个）。
    """
    history = repo.timeline()
    # 候选过滤仍按全历史判断「候选本身是否修复型提交」，保持与不限额时同一口径
    fix_hashes = {commit.hash for commit in fix_commits(history)}
    scope = history[-limit:] if limit and limit > 0 else history
    fixes = fix_commits(scope)
    mapping: dict[str, set[str]] = {}
    total = len(fixes)
    if total == 0:
        return mapping

    def record(fix_hash: str, candidates: set[str]) -> None:
        for candidate in candidates:
            if candidate not in fix_hashes:
                mapping.setdefault(candidate, set()).add(fix_hash)

    if max_workers > 1 and total > 1:
        with ThreadPoolExecutor(max_workers=min(max_workers, total)) as pool:
            futures = {pool.submit(suspect_commits, repo, fix.hash): fix.hash for fix in fixes}
            for index, future in enumerate(as_completed(futures), start=1):
                record(futures[future], future.result())
                if progress is not None and (index % 10 == 0 or index == total):
                    progress(index, total)
    else:
        for index, fix in enumerate(fixes, start=1):
            record(fix.hash, suspect_commits(repo, fix.hash))
            if progress is not None and (index % 10 == 0 or index == total):
                progress(index, total)
    return mapping


def defect_introducing_commits(repo: GitRepo) -> set[str]:
    """返回被判为「引入缺陷」的提交集合（D19 步骤 4~5）。"""
    return set(defect_introducing_map(repo))


def label_defect_introducing(repo: GitRepo) -> dict[str, bool]:
    """为分析范围内（时间线内）的每个提交给出缺陷引入标签（D19）。

    分析范围之外、尚未标注的提交不在结果中，由调用方保持其为空。
    """
    mapping = defect_introducing_map(repo)
    return {commit.hash: commit.hash in mapping for commit in repo.timeline()}


def label_defect_types(repo: GitRepo) -> dict[str, str]:
    """为被标为引入缺陷的提交给出缺陷类型；无法判定者不出现在结果中（3.10）。"""
    by_hash = {commit.hash: commit for commit in repo.timeline()}
    labels = label_defect_introducing(repo)
    # 只在引入提交上分类，避免对全部提交重复做关键词匹配

    types: dict[str, str] = {}
    for commit_hash, is_introducing in labels.items():
        if not is_introducing:
            continue
        defect_type = classify_defect_type(by_hash[commit_hash].message)
        if defect_type is not None:
            types[commit_hash] = defect_type
    return types


def _mentions(lowered: str, keyword: str) -> bool:
    """ASCII 关键词按词边界匹配，中日韩关键词按包含匹配。"""
    if keyword.isascii():
        return re.search(rf"(?<![a-z0-9]){re.escape(keyword)}(?![a-z0-9])", lowered) is not None
    return keyword in lowered
