## ADDED Requirements

### Requirement: 公开数据集独立训练

系统 SHALL 支持用已登记的公开数据集独立训练模型：训练输入为数据集自带的特征列与标签列，MUST NOT 依赖任何仓库的提交或特征。训练 MUST 按提交时间切分训练集与测试集，MUST 只在训练集上拟合归一化区间，并把测试集打分留存用于按阈值重算指标。产出的模型 MUST 登记为跨仓库模型（`repository_id` 为空），可用于任意仓库的预测与解释。

#### Scenario: 用自带特征的数据集训练

- **WHEN** 用户指定一个含 14 维 Kamei 特征列与提交时间列的数据集发起训练
- **THEN** 系统按时间切分样本、训练所选模型，产出的每条模型记录都带 AUC、F1、Precision、Recall、MCC 与 effort-aware 指标，且 `repository_id` 为空

#### Scenario: 数据集缺少特征列

- **WHEN** 用户指定的数据集只有 `commit_hash` 与标签列，没有特征列
- **THEN** 系统返回错误码 `DATASET_FEATURES_MISSING`，不创建任何模型记录

#### Scenario: 数据集缺少提交时间

- **WHEN** 数据集含特征列但缺少提交时间列，无法按时间切分
- **THEN** 系统返回错误码 `DATASET_FEATURES_MISSING`，并在提示中说明缺少提交时间

#### Scenario: 测试集正例不足

- **WHEN** 按时间切分后的测试集正例数低于训练门槛
- **THEN** 系统返回错误码 `INSUFFICIENT_LABELED_SAMPLES`，不启用任何新模型
