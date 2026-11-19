# cross-repo-prediction Specification

## Purpose
定义使用任一已训练模型预测其他仓库提交时的模型来源标注、特征集兼容性检查、跨仓库使用边界与不兼容时的降级行为，确保预测结果可追溯且不会误用模型。

## Requirements

### Requirement: 跨仓库预测

系统 SHALL 允许用任意已训练模型预测任意仓库的提交，并 MUST 标注模型来源
（`model_scope`：`repo` / `cross` / `global` 与 `model_source_repository_id`）。

跨仓库预测写入的预测结果 MUST 对目标仓库可见：目标仓库的风险列表、提交详情、趋势、模块分布与 CSV 导出
MUST 使用同一模型口径并包含这批预测，MUST NOT 因模型归属于其他仓库而被过滤掉。

#### Scenario: 用 A 仓库模型预测 B 仓库
- **WHEN** 用户提交 `model_run_id`（A 仓库训练）与 `repository_id`（B 仓库）
- **THEN** 系统用该模型预测 B 仓库提交，返回 `model_scope` 为 `cross`

#### Scenario: 跨仓库预测在目标仓库可见
- **WHEN** B 仓库只有 A 仓库模型产出的预测，没有自己的模型
- **THEN** B 仓库的风险列表返回这批预测，`model_scope` 为 `cross`，趋势与模块分布使用同一模型

#### Scenario: 跨仓库模型与本地模型并存
- **WHEN** B 仓库既有自己训练的模型，也有 A 仓库模型产出的预测
- **THEN** 系统优先使用 B 仓库最近一次预测所用模型；没有预测时使用 AUC 最优且已产出 B 仓库预测的模型，四个页面取到同一个模型

#### Scenario: 特征集不匹配
- **WHEN** 模型使用语义特征集，而目标仓库只有 14 维特征
- **THEN** 系统返回 FEATURE_SET_MISMATCH，不写入预测

#### Scenario: 模型产物缺失
- **WHEN** 模型记录存在但 `.pkl` 产物不存在
- **THEN** 系统返回 PREDICTION_NOT_READY

#### Scenario: 模型或仓库不存在
- **WHEN** `model_run_id` 或 `repository_id` 不存在
- **THEN** 分别返回 MODEL_RUN_NOT_FOUND / REPOSITORY_NOT_FOUND
