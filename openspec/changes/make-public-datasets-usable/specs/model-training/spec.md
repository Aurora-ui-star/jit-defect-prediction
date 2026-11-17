## ADDED Requirements

### Requirement: 公开数据集基准训练

系统 SHALL 支持直接使用公开数据集自带的 14 维特征训练模型，不依赖 Git 仓库或 SZZ 标注。训练 MUST 按提交时间切分训练集与测试集，MUST 复用经典与深度共 8 种模型，并 MUST 记录 AUC/F1/Precision/MCC 与 Popt/Recall@20%LOC 两类指标。基准模型 MUST NOT 自动成为任何仓库的生效模型。

#### Scenario: 在 Kamei 数据集上训练
- **WHEN** 用户在模型训练页选择「公开数据集」、项目与模型并发起基准训练
- **THEN** 系统用数据集自带特征按时间切分训练，返回批次状态、切分数量与各模型指标

#### Scenario: 数据缺失
- **WHEN** 数据集样本缺少标签、提交时间或 14 维特征中的任意一项
- **THEN** 该样本不参与训练；没有可用样本时返回 INSUFFICIENT_LABELED_SAMPLES

#### Scenario: 基准模型作用域
- **WHEN** 一批公开数据集模型训练完成
- **THEN** 这些模型记录 `data_source=public_dataset` 且不改变任何仓库或全局生效模型

#### Scenario: 提升为全局默认
- **WHEN** 用户勾选「训练后把最优模型设为全局默认」或手动点击「设为全局默认」
- **THEN** 该模型成为全局生效模型，仓库没有可用模型时可用于兜底预测
