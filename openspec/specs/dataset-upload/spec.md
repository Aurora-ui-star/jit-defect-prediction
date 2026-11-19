# dataset-upload Specification

## Purpose
定义用户上传两列 CSV 样本时的字段解析、提交哈希与标签校验、重复样本去重、质量结论统计和数据集登记行为，保证导入数据可追溯且质量可控。

## Requirements

### Requirement: CSV 样本上传

系统 SHALL 接收用户上传的两列 CSV（`commit_hash`、`is_defect_introducing`），解析为样本并登记为数据集。系统 MUST 校验提交哈希格式与标签取值，MUST 对重复提交去重，并 MUST 记录质量结论（总行数、有效、无效、重复、正例数）。

#### Scenario: 上传 100 行有效样本
- **WHEN** 用户上传 100 行有效 CSV
- **THEN** 创建数据集记录，`sample_count` 为 100，质量结论包含总行数、有效数与正例数

#### Scenario: 非法行与重复行
- **WHEN** CSV 中存在非法哈希、非法标签或重复提交哈希
- **THEN** 这些行不计入样本，质量结论分别计入无效与重复

#### Scenario: 缺少必需列
- **WHEN** CSV 缺少 `commit_hash` 或 `is_defect_introducing` 列
- **THEN** 系统返回 DATASET_UPLOAD_INVALID

#### Scenario: 没有有效行
- **WHEN** CSV 所有行都校验失败
- **THEN** 系统返回 DATASET_QUALITY_CHECK_FAILED，不创建数据集

#### Scenario: 未给出标签
- **WHEN** 某行标签为空
- **THEN** 该样本标签为 NULL（未标注），MUST NOT 记为 false

### Requirement: 上传样本查询

系统 SHALL 支持分页查询某个数据集的上传样本，并返回提交哈希与标签。

#### Scenario: 分页查看样本
- **WHEN** 用户查询某数据集的上传样本并指定页码与每页条数
- **THEN** 返回该页样本与总数

#### Scenario: 数据集不存在
- **WHEN** 查询不存在的数据集
- **THEN** 系统返回 DATASET_NOT_FOUND

### Requirement: 上传上限

系统 MUST 限制上传文件体积与行数（默认 20 MB、50 万行），超过上限时返回
DATASET_UPLOAD_INVALID，避免整块读入内存导致服务卡死或被 OOM。

#### Scenario: 文件超过体积上限
- **WHEN** 上传的 CSV 超过 20 MB
- **THEN** 系统返回 DATASET_UPLOAD_INVALID，不创建数据集

#### Scenario: 行数超过上限
- **WHEN** CSV 数据行超过 50 万行
- **THEN** 系统返回 DATASET_UPLOAD_INVALID，不创建数据集

### Requirement: Excel 样本上传与导出

系统 SHALL 接受 XLSX 样本文件，MUST 使用与 CSV 相同的哈希校验、标签解析、去重与质量统计。样本集与风险清单 SHALL 支持导出 XLSX。

#### Scenario: 上传 XLSX
- **WHEN** 用户上传包含 `commit_hash` 与 `is_defect_introducing` 两列的 XLSX
- **THEN** 系统按与 CSV 相同口径解析并返回样本数与质量结论

#### Scenario: 导出 XLSX
- **WHEN** 用户选择导出 Excel
- **THEN** 下载文件的扩展名为 `.xlsx`，首行为与 CSV 相同的列名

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

### Requirement: 数据集列表查询

系统 SHALL 支持查询已登记的数据集列表，返回每个数据集的标识、名称、来源、标签体系、样本数与登记时间，供训练页选择标签来源时使用。
列表 MUST 按登记时间倒序排列；没有数据集时 MUST 返回空列表而不是错误。

#### Scenario: 查询已有数据集

- **WHEN** 用户请求数据集列表，库里已有若干数据集
- **THEN** 返回这些数据集的标识、名称、样本数与登记时间，最近登记的在前

#### Scenario: 没有任何数据集

- **WHEN** 库里还没有任何数据集
- **THEN** 返回空列表与总数 0，不返回错误
