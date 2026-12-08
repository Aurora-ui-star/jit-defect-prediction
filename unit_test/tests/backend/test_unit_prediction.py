# === AI 辅助说明 ===
# 本文件共 11 条测试用例
# [AI生成]：0 条
# [AI生成-人工修改]：10 条
# [手写]：1 条
# 使用工具：DeepSeek Harness（deepseek-v3.2）
# 提示词见：prompts/unit_prediction_07.md
"""缺陷结论判定的单元测试：概率 → 「有缺陷 / 无缺陷」。

这是全系统唯一的提交级判定口径（后端 ``classify_risk``），必须与前端
``risk.ts`` 的 ``riskLevelOf`` 完全一致；边界值「恰好等于阈值」归入有缺陷。
"""

from __future__ import annotations

import pytest

from app.models.prediction import RiskLevel, classify_risk


@pytest.mark.parametrize(
    ("probability", "expected"),
    [
        (0.92, RiskLevel.HIGH),  # 正常：明显高于阈值
        (0.10, RiskLevel.LOW),  # 正常：明显低于阈值
        (0.50, RiskLevel.HIGH),  # 边界：恰好等于阈值 → 有缺陷
        (0.4999, RiskLevel.LOW),  # 边界：阈值下方一位
        (0.00, RiskLevel.LOW),  # 边界：概率下界 0
        (1.00, RiskLevel.HIGH),  # 边界：概率上界 1
    ],
)
# 来源：[AI生成-人工修改]
def test_classify_risk_uses_default_threshold(probability: float, expected: RiskLevel) -> None:
    """等价类：高于 / 低于阈值；边界：阈值本身、0 与 1。"""
    # Arrange：参数已就位
    # Act
    result = classify_risk(probability)
    # Assert（已复核）
    assert result is expected


@pytest.mark.parametrize(
    ("probability", "threshold", "expected"),
    [
        (0.55, 0.6, RiskLevel.LOW),  # 正常：低于自定义阈值
        (0.60, 0.6, RiskLevel.HIGH),  # 边界：等于自定义阈值
        (0.69, 0.6, RiskLevel.HIGH),  # 正常：高于自定义阈值
        (0.95, 0.99, RiskLevel.LOW),  # 边界：高阈值下仍判无缺陷
    ],
)
# 来源：[AI生成-人工修改]
def test_classify_risk_honours_custom_threshold(
    probability: float, threshold: float, expected: RiskLevel
) -> None:
    """等价类：自定义阈值高于 / 低于概率；边界：恰在阈值上。"""
    # Arrange：参数已就位
    # Act
    result = classify_risk(probability, threshold)
    # Assert（已复核）
    assert result is expected


# 来源：[手写]
def test_classify_risk_never_returns_medium() -> None:
    """判别结果只有两档，不会返回 MEDIUM（MEDIUM 仅用于行级可疑度）。"""
    # Arrange：覆盖下界、阈值附近与上界
    probabilities = [0.0, 0.3, 0.5, 0.7, 1.0]

    # Act
    levels = {classify_risk(probability) for probability in probabilities}

    # Assert（已复核）
    assert levels == {RiskLevel.HIGH, RiskLevel.LOW}
