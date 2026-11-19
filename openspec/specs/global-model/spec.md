# global-model Specification

## Purpose
定义使用全部仓库已标注样本训练全局模型、在训练完成后选择并切换系统生效模型的行为，同时规定没有可用样本时的失败语义。

## Requirements

### Requirement: 全局模型训练

系统 SHALL 支持用所有仓库的已标注样本训练全局模型（`model_run.repository_id` 为空），
并 SHALL 在训练完成后把最优全局模型设为系统生效模型。
全局训练 MUST NOT 改变仓库级模型（`model_run.repository_id` 非空）的生效状态。

#### Scenario: 训练全局模型
- **WHEN** 用户触发 `POST /models/global`
- **THEN** 系统用全部仓库样本训练所选模型，返回全局模型记录且 `repository_id` 为 null

#### Scenario: 全局训练不影响仓库模型
- **WHEN** 仓库 B 已有生效的仓库模型，随后训练全局模型
- **THEN** B 的仓库模型仍为生效状态，B 的风险列表继续使用仓库模型，`model_scope` 为 `repo`

#### Scenario: 没有可用样本
- **WHEN** 所有仓库都没有已标注且特征完整的样本
- **THEN** 系统返回 INSUFFICIENT_LABELED_SAMPLES

#### Scenario: 模型取值非法
- **WHEN** 请求里的模型键不在注册表中
- **THEN** 系统返回 TRAIN_CONFIG_INVALID

### Requirement: 全局模型兜底与来源标注

本仓库没有任何可用预测时，系统 SHALL 回退到全局模型，并在风险列表中标明模型来源。
本仓库已有跨仓库模型产出的预测时，MUST 优先展示该批预测（`model_scope` 为 `cross`），MUST NOT 用全局模型覆盖。

#### Scenario: 使用全局模型
- **WHEN** 某仓库没有自己的模型，也没有任何模型产出该仓库的预测，只有全局模型可用
- **THEN** 风险列表按全局模型返回（可能为空），`model_scope` 为 `global`

#### Scenario: 使用本仓库模型
- **WHEN** 该仓库有自己的模型且已生效
- **THEN** 风险列表优先使用本仓库模型，`model_scope` 为 `repo`

#### Scenario: 跨仓库预测优先于全局兜底
- **WHEN** 该仓库没有自己的模型，但有 A 仓库模型产出的预测
- **THEN** 风险列表使用 A 仓库模型，`model_scope` 为 `cross`，不回退到全局模型
