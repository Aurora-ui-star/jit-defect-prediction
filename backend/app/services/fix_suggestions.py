"""缺陷修复建议（任务 7.14）。

在既有风险归因（``prediction.top_factors``）之上追加「往哪个方向改」：按特征查
预置的修复方向模板，保证每条建议都能追溯到一个或多个具体风险因素（design D17）。

- 不自由生成文本：建议由映射表决定，同一归因下结果稳定、可写单测；
- 没有可识别的正贡献因素时返回空列表与明确提示，不臆造建议；
- 建议是**方向性提示**，响应中必须带免责说明，避免被当成可直接应用的补丁。
"""

from __future__ import annotations

from typing import Any

from app.services.localization import LABEL_TO_NAME

DISCLAIMER = "以下为方向性提示，用于确定评审重点，不代表可直接应用的代码补丁。"

UNAVAILABLE = "该提交没有可用的风险归因数据，无法生成修复建议。"

#: 每个特征对应的修复方向（与 Kamei 14 维一一对应）。
FIX_DIRECTIONS: dict[str, str] = {
    "f1_ns": "把跨子系统的大改动拆成按子系统分批的提交，缩小单次评审范围",
    "f2_nd": "按目录拆分提交，避免一次改动跨过多目录",
    "f3_nf": "缩小单次提交的文件范围，把无关修改拆到独立提交",
    "f4_entropy": "把分散在多个文件的改动收敛到同一逻辑单元，降低变更熵",
    "f5_la": "控制单次新增代码量，把大改动拆成可评审的小步提交",
    "f6_ld": "大量删除代码前补充迁移说明与回归测试，确认调用方已同步修改",
    "f7_lt": "改动大文件时补充针对该文件的测试，并拆分无关修改",
    "f8_fix": "确认修复提交覆盖根因，并补充回归用例防止再次引入",
    "f9_ndev": "涉及多名开发者时明确改动边界，合并前做交叉评审",
    "f10_age": "长期未变更的文件改动需补充回归测试，重点检查兼容性",
    "f11_sexp": "请熟悉该子系统的成员参与评审，并补充上下文说明",
    "f12_rexp": "近期对该模块改动较少，建议补充变更说明与测试",
    "f13_exp": "经验不足时安排结对评审，并补充针对改动的测试",
    "f14_nuc": "该文件历史变更频繁，优先检查与近期改动的冲突",
}


def build_fix_suggestions(top_factors: Any) -> tuple[list[dict[str, Any]], str | None]:
    """按风险因素生成修复建议。

    返回 ``(建议列表, 不可用原因)``：建议列表为空时原因为非空字符串。
    同一条建议若被多个因素命中，会把这些因素合并进 ``risk_factors``，避免重复。
    """
    merged: dict[str, dict[str, Any]] = {}
    for item in top_factors or []:
        if not isinstance(item, dict):
            continue
        label = str(item.get("feature", ""))
        name = LABEL_TO_NAME.get(label)
        contribution = float(item.get("contribution") or 0.0)
        if name is None or contribution <= 0:
            continue

        direction = FIX_DIRECTIONS[name]
        entry = merged.setdefault(direction, {"suggestion": direction, "risk_factors": []})
        if label not in entry["risk_factors"]:
            entry["risk_factors"].append(label)

    if not merged:
        return [], UNAVAILABLE
    return list(merged.values()), None


__all__ = ["DISCLAIMER", "FIX_DIRECTIONS", "UNAVAILABLE", "build_fix_suggestions"]
