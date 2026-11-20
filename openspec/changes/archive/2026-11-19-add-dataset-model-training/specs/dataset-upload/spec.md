## REMOVED Requirements

### Requirement: 上传样本参与训练

系统 SHALL 允许训练时通过 `dataset_id` 选用上传数据集的标签。特征仍取本仓库已算好的
特征；只有提交哈希能在本仓库特征中找到的样本参与训练，无法匹配的样本 MUST 被跳过。

#### Scenario: 用上传数据集训练
- **WHEN** 训练请求带上 `dataset_id`，且部分上传样本的提交哈希存在于本仓库特征中
- **THEN** 这些样本以 CSV 标签参与训练，批次配置记录 `dataset_id` 与匹配数量

#### Scenario: 完全没有匹配样本
- **WHEN** 上传数据集没有任何提交哈希能匹配本仓库特征
- **THEN** 系统返回 INSUFFICIENT_LABELED_SAMPLES
