"""修复建议：模板缺陷类型分支、提示词构造与大模型回落（C5）。

这些用例全部在只装 ``.[dev]`` 的环境下可运行——大模型调用通过 ``caller`` 注入，
不依赖外网，也不需要机器学习依赖。
"""

from __future__ import annotations

import pytest

from app.core.config import Settings
from app.services.fix_suggestions import (
    AI_DISCLAIMER,
    DISCLAIMER,
    UNAVAILABLE,
    build_fix_suggestions,
    build_prompt,
    generate_fix_suggestions,
    parse_llm_suggestions,
)

TOP_FACTORS = [
    {"feature": "NF 修改文件数", "value": 4, "contribution": 0.4, "description": "x"},
    {"feature": "LA 新增代码行数", "value": 30, "contribution": 0.2, "description": "x"},
]


class _Commit:
    """只带提示词需要字段的提交替身。"""

    def __init__(self, defect_type=None, file_diffs=None, url=None):
        self.defect_type = defect_type
        self.file_diffs = file_diffs
        self.url = url


def _settings(**overrides) -> Settings:
    base = {
        "llm_enabled": True,
        "llm_base_url": "http://example.test/v1",
        "llm_model": "test-model",
        "llm_api_key": "secret-key",
    }
    return Settings(**{**base, **overrides})


# ------------------------------------------------------------------ 配置默认值


def test_llm_is_disabled_by_default() -> None:
    """默认不启用大模型：零外部请求、零成本。"""
    assert Settings().llm_enabled is False


# ------------------------------------------------------------ 模板的缺陷类型分支


def test_defect_type_refines_first_template_suggestion() -> None:
    """缺陷类型并入第一条建议，且该建议仍指向具体风险因素。"""
    suggestions, note = build_fix_suggestions(TOP_FACTORS, defect_type="并发")

    assert note is None
    assert "并发" in suggestions[0]["suggestion"]
    assert suggestions[0]["risk_factors"] == ["NF 修改文件数"]
    # 其余建议不重复同一句缺陷类型提示
    assert all("并发" not in item["suggestion"] for item in suggestions[1:])


def test_unknown_defect_type_keeps_original_wording() -> None:
    """无法归类的缺陷类型不臆测，措辞与无类型时一致。"""
    without = build_fix_suggestions(TOP_FACTORS)
    unknown = build_fix_suggestions(TOP_FACTORS, defect_type="外星缺陷")

    assert unknown == without


def test_no_factors_yields_unavailable_note() -> None:
    """没有正贡献风险因素时不生成建议，给明确原因。"""
    suggestions, note = build_fix_suggestions([])

    assert suggestions == []
    assert note == UNAVAILABLE


# ------------------------------------------------------------------ 提示词构造


def test_prompt_contains_only_changed_lines() -> None:
    """只发改动行：未改动的上下文行与仓库地址都不进提示词。"""
    commit = _Commit(
        file_diffs={
            "src/a.py": [
                {"line": 1, "type": "context", "content": "UNCHANGED_SECRET", "in_change": False},
                {"line": 2, "type": "add", "content": "x = load()", "in_change": True},
            ]
        },
        url="https://github.com/secret/repo",
    )

    prompt = build_prompt(TOP_FACTORS, commit=commit, features={"f3_nf": 4, "f5_la": 0})

    assert "x = load()" in prompt
    assert "UNCHANGED_SECRET" not in prompt
    assert "github.com" not in prompt
    # 非零特征保留，零值特征省略
    assert "f3_nf=4" in prompt
    assert "f5_la" not in prompt


def test_prompt_lists_risk_factors_and_constraints() -> None:
    """提示词列出风险因素，并明确要求不编造文件名、只输出 JSON。"""
    prompt = build_prompt(TOP_FACTORS)

    assert "NF 修改文件数" in prompt
    assert "不得编造" in prompt
    assert "JSON" in prompt


# ------------------------------------------------------------------ 输出校验


def test_parse_drops_items_citing_unknown_factors() -> None:
    """引用未提供风险因素的条目被丢弃，只保留可追溯的条目。"""
    raw = (
        '```json\n[{"suggestion": "拆分提交", "risk_factors": ["NF 修改文件数"]},'
        '{"suggestion": "重构整个模块", "risk_factors": ["不存在的因素"]}]\n```'
    )

    result = parse_llm_suggestions(raw, ["NF 修改文件数"])

    assert [item["suggestion"] for item in result] == ["拆分提交"]


def test_parse_rejects_non_json_output() -> None:
    """不是 JSON 数组时抛错，交给调用方回落。"""
    with pytest.raises(ValueError):
        parse_llm_suggestions("建议：拆分提交", ["NF 修改文件数"])


def test_parse_caps_suggestion_count() -> None:
    """最多保留 3 条（与提示词要求一致）。"""
    raw = (
        '[{"suggestion": "a", "risk_factors": ["NF 修改文件数"]},'
        '{"suggestion": "b", "risk_factors": ["NF 修改文件数"]},'
        '{"suggestion": "c", "risk_factors": ["NF 修改文件数"]},'
        '{"suggestion": "d", "risk_factors": ["NF 修改文件数"]}]'
    )

    assert len(parse_llm_suggestions(raw, ["NF 修改文件数"])) == 3


# ------------------------------------------------------------- 生成入口的回落


def test_disabled_llm_never_calls_out() -> None:
    """开关关闭时不发起任何外部调用。"""
    called: list[str] = []

    outcome = generate_fix_suggestions(
        TOP_FACTORS,
        commit=_Commit(),
        settings=_settings(llm_enabled=False),
        caller=lambda prompt: called.append(prompt) or "[]",
    )

    assert called == []
    assert outcome.source == "template"
    assert outcome.disclaimer == DISCLAIMER


def test_enabled_llm_returns_model_suggestions() -> None:
    """开启后用模型建议，并换成「AI 生成」的免责说明。"""
    outcome = generate_fix_suggestions(
        TOP_FACTORS,
        commit=_Commit(defect_type="并发"),
        settings=_settings(),
        caller=lambda prompt: (
            '[{"suggestion": "给并发路径补测试", "risk_factors": ["NF 修改文件数"]}]'
        ),
    )

    assert outcome.source == "llm"
    assert outcome.disclaimer == AI_DISCLAIMER
    assert outcome.suggestions == [
        {"suggestion": "给并发路径补测试", "risk_factors": ["NF 修改文件数"]}
    ]


def test_llm_error_falls_back_to_template() -> None:
    """调用抛异常（断网 / 超时）时回落模板，页面不受影响。"""

    def boom(_prompt: str) -> str:
        raise TimeoutError("模拟超时")

    outcome = generate_fix_suggestions(
        TOP_FACTORS,
        commit=_Commit(defect_type="并发"),
        settings=_settings(),
        caller=boom,
    )

    assert outcome.source == "template"
    assert outcome.disclaimer == DISCLAIMER
    assert "并发" in outcome.suggestions[0]["suggestion"]


def test_llm_output_without_valid_items_falls_back() -> None:
    """模型返回的条目全部引用未知因素时回落模板，而不是给出空列表。"""
    outcome = generate_fix_suggestions(
        TOP_FACTORS,
        commit=_Commit(),
        settings=_settings(),
        caller=lambda prompt: '[{"suggestion": "随便改", "risk_factors": ["不存在"]}]',
    )

    assert outcome.source == "template"
    assert outcome.suggestions


def test_missing_endpoint_config_falls_back() -> None:
    """开关打开但未配置端点或模型名时直接走模板，不发请求。"""
    called: list[str] = []

    outcome = generate_fix_suggestions(
        TOP_FACTORS,
        settings=_settings(llm_base_url="", llm_model=""),
        caller=lambda prompt: called.append(prompt) or "[]",
    )

    assert called == []
    assert outcome.source == "template"


def test_llm_can_be_enabled_via_env(monkeypatch) -> None:
    """通过 JIT_LLM_ENABLED 环境变量开关。"""
    monkeypatch.setenv("JIT_LLM_ENABLED", "true")

    assert Settings().llm_enabled is True
