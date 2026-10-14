## Why

只给出「高风险」标签对评审员没有帮助——他还需要知道「为什么」。本变更把模型内部的特征贡献度翻译成可读的风险因素说明，落实需求文档中「必须给出解释、不能只展示数值」的约定。

## What Changes

- 向 `prediction-explanation` 能力域**新增**两项需求：风险因素归因（贡献度降序的 top 因素与对应特征值）、风险因素自然语言说明（含全零贡献度的兜底说明）。
- 引入 SHAP 归因并写入 `prediction.top_factors`。
- 明确「高风险提交至少 1 条自然语言说明」的下限要求。

## Capabilities

### New Capabilities
- 无

### Modified Capabilities
- `prediction-explanation`: 新增风险因素归因、风险因素自然语言说明两项需求

## Impact

- 开始写入 `prediction.top_factors` 字段。
- 引入 SHAP 依赖（训练与解释侧）。
- 提交详情页（`add-risk-console` 已交付）自此有可展示的解释内容。
