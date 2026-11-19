## ADDED Requirements

### Requirement: 类别不平衡处理

经典模型 SHALL 在训练时提高少数类（引入缺陷）的权重；XGBoost MUST 按训练集负正比设置 `scale_pos_weight`，逻辑回归与随机森林 MUST 使用 balanced 类别权重。

#### Scenario: 正例稀少
- **WHEN** 训练集中正例明显少于负例
- **THEN** 经典模型仍使用类别权重训练，Recall/F1 不因多数类主导而退化为 0

### Requirement: 训练预处理选项

训练 SHALL 支持缺失值策略（drop/zero/median/mean）、特征缩放（min-max/z-score）与按训练集方差保留 Top-K 特征。缩放统计与选中特征 MUST 写入模型配置，推理时 MUST 复用同一变换。

#### Scenario: 中位数填充并标准化
- **WHEN** 训练请求指定 `missing_strategy=median` 与 `scaling=standardize`
- **THEN** 缺失单元格用训练候选样本的中位数填充，并按训练集均值/标准差缩放

#### Scenario: 方差特征选择
- **WHEN** 训练请求指定 `feature_selection=variance` 与 `feature_keep=5`
- **THEN** 模型配置记录 5 个选中特征，推理只使用这些列
