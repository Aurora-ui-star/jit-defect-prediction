"""修复建议映射的单元测试（任务 7.14）。"""

from __future__ import annotations

from app.services.fix_suggestions import (
    DISCLAIMER,
    FIX_DIRECTIONS,
    UNAVAILABLE,
    build_fix_suggestions,
)


def _factor(label: str, contribution: float) -> dict:
    return {"feature": label, "value": 1, "contribution": contribution, "description": "x"}


def test_each_positive_factor_maps_to_a_suggestion() -> None:
    suggestions, note = build_fix_suggestions(
        [_factor("NF 修改文件数", 0.4), _factor("LA 新增代码行数", 0.2)]
    )

    assert note is None
    assert len(suggestions) == 2
    assert suggestions[0]["risk_factors"] == ["NF 修改文件数"]
    assert suggestions[0]["suggestion"] == FIX_DIRECTIONS["f3_nf"]


def test_short_attribution_labels_map_to_suggestions() -> None:
    """归因输出的短名（LA/NF）也必须能生成可追溯建议。"""
    suggestions, note = build_fix_suggestions([_factor("NF", 0.4), _factor("LA", 0.2)])

    assert note is None
    assert len(suggestions) == 2
    assert suggestions[0]["risk_factors"] == ["NF 修改文件数"]


def test_negative_contribution_is_not_a_risk_factor() -> None:
    suggestions, note = build_fix_suggestions([_factor("NF 修改文件数", -0.2)])

    assert suggestions == []
    assert note == UNAVAILABLE


def test_unknown_label_is_skipped() -> None:
    suggestions, note = build_fix_suggestions([_factor("不存在 特征", 0.3)])

    assert suggestions == []
    assert note == UNAVAILABLE


def test_fallback_factor_produces_no_suggestion() -> None:
    suggestions, note = build_fix_suggestions(
        [{"feature": "整体评估", "value": None, "contribution": 0.0, "description": "x"}]
    )

    assert suggestions == []
    assert note == UNAVAILABLE


def test_duplicate_factor_is_merged_into_one_suggestion() -> None:
    factor = _factor("NF 修改文件数", 0.4)

    suggestions, _ = build_fix_suggestions([factor, factor])

    assert len(suggestions) == 1
    assert suggestions[0]["risk_factors"] == ["NF 修改文件数"]


def test_every_suggestion_traces_to_at_least_one_factor() -> None:
    factors = [
        _factor(label, 0.1)
        for label in ("NF 修改文件数", "LD 删除代码行数", "AGE 文件平均年龄（天）")
    ]

    suggestions, _ = build_fix_suggestions(factors)

    assert suggestions
    assert all(item["risk_factors"] for item in suggestions)


def test_disclaimer_states_it_is_not_a_patch() -> None:
    assert "补丁" in DISCLAIMER
