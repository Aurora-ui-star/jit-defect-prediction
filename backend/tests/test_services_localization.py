"""行级可疑度分摊的单元测试（任务 7.13）。

验证：同一输入结果稳定、行集合不越界、分级口径一致、缺少归因/变更行时给出原因。
"""

from __future__ import annotations

from datetime import datetime

from app.models.commit import Commit
from app.models.prediction import Prediction
from app.services.localization import (
    HIGH_THRESHOLD,
    MEDIUM_THRESHOLD,
    level_of,
    localize,
)


def _commit(changed_lines=None) -> Commit:
    return Commit(
        repository_id=1,
        commit_hash="a" * 40,
        author="tester",
        committed_at=datetime(2026, 1, 1),
        changed_lines=changed_lines,
    )


def _prediction(top_factors) -> Prediction:
    return Prediction(
        commit_id=1,
        model_run_id=1,
        risk_probability=0.9,
        risk_level="HIGH",
        top_factors=top_factors,
    )


def _factor(label: str, contribution: float) -> dict:
    return {"feature": label, "value": 1, "contribution": contribution, "description": "x"}


CHANGED_LINES = {
    "core/a.py": [[1, 3]],
    "web/b.js": [[10, 1]],
}


def test_allocation_is_deterministic() -> None:
    commit = _commit(CHANGED_LINES)
    prediction = _prediction([_factor("LA 新增代码行数", 0.2), _factor("NF 修改文件数", 0.4)])

    first = localize(commit, prediction)
    second = localize(commit, prediction)

    assert first == second
    assert first.available is True


def test_only_changed_lines_are_returned() -> None:
    commit = _commit(CHANGED_LINES)
    prediction = _prediction([_factor("LA 新增代码行数", 0.2)])

    result = localize(commit, prediction)

    assert {(item.file, item.line) for item in result.lines} == {
        ("core/a.py", 1),
        ("core/a.py", 2),
        ("core/a.py", 3),
        ("web/b.js", 10),
    }


def test_short_attribution_labels_are_resolved() -> None:
    """归因输出的短名（LA/NF）也必须能进入行级分摊。"""
    prediction = _prediction([_factor("LA", 0.2), _factor("NF", 0.4)])

    result = localize(_commit(CHANGED_LINES), prediction)

    assert result.available is True
    assert result.lines


def test_scores_and_levels_are_consistent() -> None:
    commit = _commit(CHANGED_LINES)
    prediction = _prediction([_factor("LA 新增代码行数", 0.2)])

    result = localize(commit, prediction)

    assert result.lines[0].score == 1.0
    for item in result.lines:
        assert item.level == level_of(item.score)
        assert 0.0 <= item.score <= 1.0
        assert item.reason


def test_lines_are_sorted_by_score_descending() -> None:
    commit = _commit(CHANGED_LINES)
    prediction = _prediction([_factor("LA 新增代码行数", 0.2), _factor("NF 修改文件数", 0.4)])

    scores = [item.score for item in localize(commit, prediction).lines]

    assert scores == sorted(scores, reverse=True)


def test_file_level_factor_does_not_span_outside_changed_lines() -> None:
    commit = _commit({"core/a.py": [[5, 1]]})
    prediction = _prediction([_factor("LT 变更前文件行数", 0.3)])

    result = localize(commit, prediction)

    assert [(item.file, item.line) for item in result.lines] == [("core/a.py", 5)]
    assert result.lines[0].level == "HIGH"


def test_missing_attribution_returns_reason() -> None:
    result = localize(_commit(CHANGED_LINES), _prediction([]))

    assert result.available is False
    assert result.lines == []
    assert result.reason


def test_fallback_factor_is_not_usable_for_localization() -> None:
    """兜底因素「整体评估」贡献为 0，不能据此分摊出无依据的行级评分。"""
    prediction = _prediction(
        [{"feature": "整体评估", "value": None, "contribution": 0.0, "description": "x"}]
    )

    result = localize(_commit(CHANGED_LINES), prediction)

    assert result.available is False
    assert result.reason


def test_missing_changed_lines_returns_reason() -> None:
    result = localize(_commit(None), _prediction([_factor("LA 新增代码行数", 0.2)]))

    assert result.available is False
    assert "重新分析" in (result.reason or "")


def test_thresholds_are_bounds_inclusive() -> None:
    assert level_of(HIGH_THRESHOLD) == "HIGH"
    assert level_of(MEDIUM_THRESHOLD) == "MEDIUM"
    assert level_of(0.0) == "LOW"
