# semantic-only-feature-set Specification

## Purpose
允许单独选用代码语义特征，支持同一数据上与专家特征及融合方案进行对比。该选项使训练和推理能采用一致的输入维度，并便于单独评估语义信息的作用。

## Requirements

### Requirement: 仅代码语义特征集

系统 SHALL 支持 `feature_set = "semantic"` 的训练与预测，模型输入只包含代码语义向量各维。

#### Scenario: 训练仅语义模型
- **WHEN** 用户选择「代码语义」并用带语义向量的仓库发起训练
- **THEN** 训练成功，模型 `feature_set` 为 `semantic`，批次配置记录 `semantic`

#### Scenario: 仅语义模型预测
- **WHEN** 用 `semantic` 模型对某仓库执行预测
- **THEN** 预测成功，输入仅为语义维度；没有语义向量的提交被跳过

#### Scenario: 仓库没有语义向量
- **WHEN** 仓库只算过 Kamei 14 维、没有语义向量
- **THEN** 仅语义训练返回 `INSUFFICIENT_LABELED_SAMPLES`（或预测返回特征集不匹配），不产生全 0 输入
