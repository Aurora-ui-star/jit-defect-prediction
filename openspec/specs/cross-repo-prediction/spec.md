# cross-repo-prediction Specification

## Purpose
定义使用任一已训练模型预测其他仓库提交时的模型来源标注、特征集兼容性检查、跨仓库使用边界与不兼容时的降级行为，确保预测结果可追溯且不会误用模型。

## Requirements

### Requirement: 跨仓库预测

系统 SHALL 允许用任意已训练模型预测任意仓库的提交，并 MUST 标注模型来源
（`model_scope`：`repo` / `cross` / `global` 与 `model_source_repository_id`）。

#### Scenario: 用 A 仓库模型预测 B 仓库
- **WHEN** 用户提交 `model_run_id`（A 仓库训练）与 `repository_id`（B 仓库）
- **THEN** 系统用该模型预测 B 仓库提交，返回 `model_scope` 为 `cross`

#### Scenario: 特征集不匹配
- **WHEN** 模型使用语义特征集，而目标仓库只有 14 维特征
- **THEN** 系统返回 FEATURE_SET_MISMATCH，不写入预测

#### Scenario: 模型产物缺失
- **WHEN** 模型记录存在但 `.pkl` 产物不存在
- **THEN** 系统返回 PREDICTION_NOT_READY

#### Scenario: 模型或仓库不存在
- **WHEN** `model_run_id` 或 `repository_id` 不存在
- **THEN** 分别返回 MODEL_RUN_NOT_FOUND / REPOSITORY_NOT_FOUND
