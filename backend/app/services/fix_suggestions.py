"""缺陷修复建议（任务 7.14 / C5）。

在既有风险归因（``prediction.top_factors``）之上追加「往哪个方向改」。有两条路径：

- **模板（默认）**：按特征查预置的修复方向，同一归因下结果稳定、可写单测；提交带有历史
  缺陷类型时，把针对性提示并入第一条建议。
- **大模型（可选）**：显式开启 ``JIT_LLM_ENABLED`` 后，把「改动行摘要 + Kamei 特征 + 风险因素」
  交给模型生成更具体的建议。模型输出逐条校验，引用未提供风险因素的条目直接丢弃；
  超时、报错、无法解析时**自动回落到模板**。

两条路径共同的口径：

- 每条建议都必须能追溯到具体的风险因素，不臆造；
- 建议是**方向性提示**，响应中必须带免责说明；大模型来源额外标注「AI 生成，仅供参考」。
"""

from __future__ import annotations

import json
import logging
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from app.core.config import Settings, get_settings
from app.models.feature_vector import FEATURE_LABELS
from app.services.localization import LABEL_TO_NAME

logger = logging.getLogger(__name__)

DISCLAIMER = "以下为方向性提示，用于确定评审重点，不代表可直接应用的代码补丁。"

AI_DISCLAIMER = "以下建议由大模型生成，仅供参考，不代表可直接应用的代码补丁。"

UNAVAILABLE = "该提交没有可用的风险归因数据，无法生成修复建议。"

MAX_SUGGESTIONS = 3
"""最多保留的建议条数；模板按特征自然合并，通常不超过 3 条。"""

MAX_FILES = 5
MAX_LINES_PER_FILE = 12
MAX_TOTAL_LINES = 40
MAX_LINE_LENGTH = 160
"""改动摘要的截断上限：只发改动行，不把整份文件塞进提示词。"""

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

#: 历史缺陷类型 → 模板的针对性提示；不在表中的类型走通用提示，不臆测具体手段。
DEFECT_TYPE_HINTS: dict[str, str] = {
    "空指针": "历史缺陷类型为「空指针」，重点核对新增代码中的空值与可空引用",
    "并发": "历史缺陷类型为「并发」，重点核对共享状态、锁与线程安全的改动",
    "资源泄漏": "历史缺陷类型为「资源泄漏」，重点核对资源释放与异常路径上的清理",
    "边界条件": "历史缺陷类型为「边界条件」，重点核对边界值与越界场景的处理",
    "性能": "历史缺陷类型为「性能」，重点评估改动对时延与内存的影响",
    "接口契约": "历史缺陷类型为「接口契约」，重点核对接口签名与调用方兼容性",
    "配置": "历史缺陷类型为「配置」，重点核对配置项默认值与环境差异",
    "逻辑错误": "历史缺陷类型为「逻辑错误」，重点核对条件分支与状态转移",
}


@dataclass(frozen=True)
class SuggestionOutcome:
    """一次修复建议生成的结果。"""

    suggestions: list[dict[str, Any]]
    note: str | None
    """不可用原因；有建议时为 None。"""
    disclaimer: str
    source: str
    """``template`` 或 ``llm``；供测试与前端角标区分来源。"""


def _positive_factors(top_factors: Any) -> list[tuple[str, float]]:
    """从 ``top_factors`` 中取出「标签 → 贡献度」，只保留能识别且为正贡献的项。"""
    factors: list[tuple[str, float]] = []
    for item in top_factors or []:
        if not isinstance(item, Mapping):
            continue
        label = str(item.get("feature", ""))
        name = LABEL_TO_NAME.get(label)
        contribution = float(item.get("contribution") or 0.0)
        if name is None or contribution <= 0:
            continue
        factors.append((name, contribution))
    return factors


def build_fix_suggestions(
    top_factors: Any,
    *,
    defect_type: str | None = None,
) -> tuple[list[dict[str, Any]], str | None]:
    """按风险因素生成模板修复建议。

    返回 ``(建议列表, 不可用原因)``：建议列表为空时原因为非空字符串。
    同一条建议若被多个因素命中，会把这些因素合并进 ``risk_factors``，避免重复。
    提交带有历史缺陷类型时，针对性提示并入**第一条**建议，避免每条都重复同一句。
    """
    merged: dict[str, dict[str, Any]] = {}
    for name, _contribution in _positive_factors(top_factors):
        direction = FIX_DIRECTIONS[name]
        label = _label_of(name)
        entry = merged.setdefault(direction, {"suggestion": direction, "risk_factors": []})
        if label not in entry["risk_factors"]:
            entry["risk_factors"].append(label)

    if not merged:
        return [], UNAVAILABLE

    suggestions = list(merged.values())
    hint = DEFECT_TYPE_HINTS.get(defect_type or "")
    if hint:
        suggestions[0] = {
            **suggestions[0],
            "suggestion": f"{suggestions[0]['suggestion']}；{hint}",
        }
    return suggestions, None


def _label_of(name: str) -> str:
    """特征名 → 展示标签（与 ``top_factors`` 中 ``feature`` 的取值一致）。"""
    return FEATURE_LABELS.get(name, name)


def _diff_summary(commit: Any) -> str:
    """只取 ``in_change`` 的改动行，按文件分组并截断。"""
    diffs = getattr(commit, "file_diffs", None)
    if not isinstance(diffs, Mapping):
        return "（无改动行摘要）"

    lines: list[str] = []
    for path, rows in list(diffs.items())[:MAX_FILES]:
        changed = [
            row for row in (rows or []) if isinstance(row, Mapping) and row.get("in_change") is True
        ]
        if not changed:
            continue
        lines.append(f"文件 {path}:")
        for row in changed[:MAX_LINES_PER_FILE]:
            content = str(row.get("content", "")).strip()[:MAX_LINE_LENGTH]
            lines.append(f"  {row.get('type', '')} 行 {row.get('line', '')}: {content}")
        if len(lines) >= MAX_TOTAL_LINES:
            break
    return "\n".join(lines[:MAX_TOTAL_LINES]) if lines else "（无改动行摘要）"


def _feature_summary(features: Any) -> str:
    """只列非零特征，减少提示词里的噪声。"""
    if not isinstance(features, Mapping) or not features:
        return "（无特征数据）"
    parts = [
        f"{key}={value}" for key, value in features.items() if value not in (None, 0, 0.0, False)
    ]
    return "、".join(parts) if parts else "（全部特征为默认值）"


def build_prompt(
    top_factors: Any,
    *,
    commit: Any = None,
    features: Any = None,
) -> str:
    """构造大模型提示词：只包含改动行、特征与风险因素三块。"""
    factors = "\n".join(
        f"- {_label_of(name)}（贡献 {contribution:+.4f}）"
        for name, contribution in _positive_factors(top_factors)
    )
    return (
        "你是代码评审助手。请只根据下面给出的改动摘要与风险因素，给出至多 "
        f"{MAX_SUGGESTIONS} 条具体、可执行的修复建议。\n"
        "要求：\n"
        "1. 只能引用下面列出的文件名与风险因素名称，不得编造未出现的文件名、函数名或行号；\n"
        "2. 每条建议必须关联至少一个风险因素，并原样使用其名称；\n"
        '3. 只输出 JSON 数组，每项形如 {"suggestion": "...", "risk_factors": ["..."]}，'
        "不要输出其它文字。\n\n"
        f"【改动摘要】\n{_diff_summary(commit)}\n\n"
        f"【风险因素】\n{factors or '（无）'}\n\n"
        f"【Kamei 特征】\n{_feature_summary(features)}\n"
    )


def _call_llm(prompt: str, settings: Settings) -> str:
    """调用 OpenAI 兼容的 chat completions 接口。用标准库，不引入 HTTP 客户端依赖。"""
    payload = json.dumps(
        {
            "model": settings.llm_model,
            "messages": [
                {"role": "system", "content": "你是严谨的代码评审助手，只输出 JSON。"},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
        }
    ).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if settings.llm_api_key:
        headers["Authorization"] = f"Bearer {settings.llm_api_key}"
    request = urllib.request.Request(
        f"{settings.llm_base_url.rstrip('/')}/chat/completions",
        data=payload,
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=settings.llm_timeout_seconds) as response:
        body = json.loads(response.read().decode("utf-8"))
    return str(body["choices"][0]["message"]["content"])


def parse_llm_suggestions(raw: str, allowed_labels: Sequence[str]) -> list[dict[str, Any]]:
    """解析并校验模型输出；引用未知风险因素的条目直接丢弃。

    解析失败抛 ``ValueError``，由调用方决定回落——校验逻辑不吞异常，
    便于单测区分「格式错」与「内容不合格」。
    """
    start = raw.find("[")
    end = raw.rfind("]")
    if start == -1 or end <= start:
        raise ValueError("模型输出不含 JSON 数组")
    payload = json.loads(raw[start : end + 1])
    if not isinstance(payload, list):
        raise ValueError("模型输出的 JSON 不是数组")

    allowed = set(allowed_labels)
    suggestions: list[dict[str, Any]] = []
    for item in payload:
        if not isinstance(item, Mapping):
            continue
        suggestion = str(item.get("suggestion", "")).strip()
        if not suggestion:
            continue
        cited = [str(label) for label in item.get("risk_factors") or [] if str(label) in allowed]
        if not cited:
            # 引用未提供的风险因素 → 丢弃，不伪造可追溯性
            continue
        suggestions.append({"suggestion": suggestion, "risk_factors": cited})
        if len(suggestions) >= MAX_SUGGESTIONS:
            break
    return suggestions


def generate_fix_suggestions(
    top_factors: Any,
    *,
    commit: Any = None,
    features: Any = None,
    settings: Settings | None = None,
    caller: Callable[[str], str] | None = None,
) -> SuggestionOutcome:
    """生成修复建议：默认模板；开启且配置完整时尝试大模型，任何失败都回落模板。

    ``caller`` 用于测试注入（参数是提示词，返回模型原始输出）；为 None 时走
    :func:`_call_llm`。
    """
    config = settings or get_settings()
    template, note = build_fix_suggestions(
        top_factors,
        defect_type=getattr(commit, "defect_type", None),
    )
    fallback = SuggestionOutcome(template, note, DISCLAIMER, "template")

    if not config.llm_enabled or not config.llm_base_url or not config.llm_model:
        return fallback
    if not template:
        # 没有可追溯的风险因素，叫模型也只会得到无依据的建议
        return fallback

    prompt = build_prompt(top_factors, commit=commit, features=features)
    try:
        raw = caller(prompt) if caller is not None else _call_llm(prompt, config)
        suggestions = parse_llm_suggestions(
            raw, [_label_of(name) for name, _ in _positive_factors(top_factors)]
        )
    except Exception:  # noqa: BLE001 - 外部服务不可用不应拖垮详情页
        logger.warning("大模型修复建议生成失败，回落到模板", exc_info=True)
        return fallback
    if not suggestions:
        logger.warning("大模型未给出可追溯的修复建议，回落到模板")
        return fallback
    return SuggestionOutcome(suggestions, None, AI_DISCLAIMER, "llm")


__all__ = [
    "AI_DISCLAIMER",
    "DEFECT_TYPE_HINTS",
    "DISCLAIMER",
    "FIX_DIRECTIONS",
    "SuggestionOutcome",
    "UNAVAILABLE",
    "build_fix_suggestions",
    "build_prompt",
    "generate_fix_suggestions",
    "parse_llm_suggestions",
]
