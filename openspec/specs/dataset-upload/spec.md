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

### Requirement: 上传样本参与训练

系统 SHALL 允许训练时通过 `dataset_id` 选用上传数据集的标签。特征仍取本仓库已算好的
特征；只有提交哈希能在本仓库特征中找到的样本参与训练，无法匹配的样本 MUST 被跳过。

#### Scenario: 用上传数据集训练
- **WHEN** 训练请求带上 `dataset_id`，且部分上传样本的提交哈希存在于本仓库特征中
- **THEN** 这些样本以 CSV 标签参与训练，批次配置记录 `dataset_id` 与匹配数量

#### Scenario: 完全没有匹配样本
- **WHEN** 上传数据集没有任何提交哈希能匹配本仓库特征
- **THEN** 系统返回 INSUFFICIENT_LABELED_SAMPLES

### Requirement: 上传上限

系统 MUST 限制上传文件体积与行数（默认 20 MB、50 万行），超过上限时返回
DATASET_UPLOAD_INVALID，避免整块读入内存导致服务卡死或被 OOM。

#### Scenario: 文件超过体积上限
- **WHEN** 上传的 CSV 超过 20 MB
- **THEN** 系统返回 DATASET_UPLOAD_INVALID，不创建数据集

#### Scenario: 行数超过上限
- **WHEN** CSV 数据行超过 50 万行
- **THEN** 系统返回 DATASET_UPLOAD_INVALID，不创建数据集

### Requirement: 数据集数量不设配额

系统 MUST NOT 对每账号的数据集数量设置固定上限；无论账号已有多少上传或导入的数据集，新的数据集上传与公开数据集导入请求仍 MUST 正常受理，不得返回 `QUOTA_EXCEEDED`。

#### Scenario: 上传第 21 个数据集仍成功

- **WHEN** 某账号名下已有 20 个及以上数据集，并再次调用 `POST /api/v1/datasets/upload` 上传新的 CSV 数据集
- **THEN** 请求不因数据集数量被拒绝，不返回 403 `QUOTA_EXCEEDED`
- **AND** 数据集按正常的名称、内容与质量校验处理

#### Scenario: 导入第 21 个公开数据集仍成功

- **WHEN** 某账号名下已有 20 个及以上数据集，并再次调用 `POST /api/v1/datasets/import` 导入新的公开数据集
- **THEN** 请求不因数据集数量被拒绝，不返回 403 `QUOTA_EXCEEDED`
- **AND** 数据集按正常的标识、来源与重复校验处理
