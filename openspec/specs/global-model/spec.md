# global-model Specification

## Purpose
定义使用全部仓库已标注样本训练全局模型、在训练完成后选择并切换系统生效模型的行为，同时规定没有可用样本时的失败语义。

## Requirements

### Requirement: 全局模型训练

系统 SHALL 支持用所有仓库的已标注样本训练全局模型（`model_run.repository_id` 为空），
并 SHALL 在训练完成后把最优全局模型设为系统生效模型。

#### Scenario: 训练全局模型
- **WHEN** 用户触发 `POST /models/global`
- **THEN** 系统用全部仓库样本训练所选模型，返回全局模型记录且 `repository_id` 为 null

#### Scenario: 没有可用样本
- **WHEN** 所有仓库都没有已标注且特征完整的样本
- **THEN** 系统返回 INSUFFICIENT_LABELED_SAMPLES

#### Scenario: 模型取值非法
- **WHEN** 请求里的模型键不在注册表中
- **THEN** 系统返回 TRAIN_CONFIG_INVALID

### Requirement: 全局模型兜底与来源标注

本仓库没有可用模型时，系统 SHALL 回退到全局模型，并在风险列表中标明模型来源。

#### Scenario: 使用全局模型
- **WHEN** 某仓库没有本仓库模型，只有全局模型可用
- **THEN** 风险列表正常返回，`model_scope` 为 `global`

#### Scenario: 使用本仓库模型
- **WHEN** 该仓库有自己的模型
- **THEN** 风险列表优先使用本仓库模型，`model_scope` 为 `repo`
