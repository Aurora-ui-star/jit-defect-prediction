## ADDED Requirements

### Requirement: 公开数据集样本落库

系统 SHALL 在导入公开数据集时把解析后的样本写入 `dataset_sample`，字段至少包含提交标识、标签、可选缺陷类型、来源项目、提交时间与可选 14 维特征。导入 MUST 记录原始行数、无效行、重复行与正例数；删除数据集时 MUST 一并删除其样本。

#### Scenario: 导入含缺陷类型的公开数据集
- **WHEN** 用户导入一个包含 `commit`、`is_buggy`、`defect_type` 列的公开数据集
- **THEN** 系统落库全部有效样本，接口返回的结构化质量明细包含原始行数、有效数、无效数、重复数与正例数

#### Scenario: 导入 Kamei 原始格式
- **WHEN** 用户导入包含 `transactionid`、`commitdate`、`bug` 与 `ns…sexp` 列的 Kamei 数据集
- **THEN** 系统把 `bug` 作为标签、把 14 列映射为 `f1_ns…f14_nuc`，并保存来源项目与提交时间

#### Scenario: 重复提交
- **WHEN** 公开数据集里同一提交哈希出现多次且开启清洗
- **THEN** 只保留首条样本，重复行计入质量明细，不写入 `dataset_sample`

#### Scenario: 删除数据集
- **WHEN** 用户删除一个已导入的数据集
- **THEN** 数据集登记与其全部样本一并删除

### Requirement: 数据集样本分布

系统 SHALL 提供数据集样本查询，返回标签分布、缺陷类型分布与来源项目分布。

#### Scenario: 查看数据集样本
- **WHEN** 用户分页查询某数据集的样本
- **THEN** 响应包含提交哈希、标签、缺陷类型，以及已标注数、正例数、负例数、缺陷类型分布

