# missing-feature-cleaning Specification

## Purpose
定义缺失特征样本的入库、清洗与预测跳过规则。便于用户保留原始记录并区分缺失值与有效的零值，避免不完整的输入影响预测结果。

## Requirements

### Requirement: 缺失特征可入库并清洗

系统 SHALL 允许特征向量缺某一维（存为 NULL），统计时计入 `missing`，
并在清洗 `drop_missing` 步骤中排除这些样本。

#### Scenario: 统计缺失特征
- **WHEN** 某仓库存在一条特征为 NULL 的样本
- **THEN** `GET /repositories/{id}/sample-stats` 的 `missing` 至少为 1

#### Scenario: 清洗排除缺失样本
- **WHEN** 用户选择「处理缺失特征」执行清洗
- **THEN** 缺特征样本被标记为排除，`after.total` 相应减少

### Requirement: 预测跳过缺特征样本

预测 SHALL 跳过缺少所需特征的提交，不得把 NULL 当作 0 输入模型。

#### Scenario: 仓库含缺特征提交
- **WHEN** 用模型预测含 NULL 特征的仓库
- **THEN** 该提交不产生预测，响应 `skipped` 计数包含它
