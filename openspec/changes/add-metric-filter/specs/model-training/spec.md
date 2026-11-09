## ADDED Requirements

### Requirement: 指标列过滤

系统 SHALL 支持在查询模型评估结果时按指标名过滤返回的指标列；未指定过滤条件时返回全部指标。系统 MUST 对非法的指标名给出明确错误，不得静默忽略。

#### Scenario: 默认返回全部指标
- **WHEN** 用户未指定 `metrics` 参数查询模型列表
- **THEN** 系统返回全部评估指标字段

#### Scenario: 按勾选指标过滤
- **WHEN** 用户指定 `metrics=auc,mcc` 查询模型列表
- **THEN** 系统只返回 `auc` 与 `mcc` 两项指标，其余指标字段省略

#### Scenario: 非法指标名
- **WHEN** 用户指定的 `metrics` 包含不存在的指标名
- **THEN** 系统返回错误码 `INVALID_METRIC`，并在提示中指出非法键名
