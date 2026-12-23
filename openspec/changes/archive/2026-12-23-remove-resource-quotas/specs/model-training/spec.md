## REMOVED Requirements

### Requirement: 训练不受模型数量配额限制

系统 MUST NOT 因账号名下模型记录数量（包括已软删除记录与全局模型）达到固定上限而拒绝训练请求；训练请求只按训练自身的数据与配置校验处理。

#### Scenario: 模型记录很多时仍可发起训练

- **WHEN** 某账号名下已有超过 200 条模型记录，并调用 `POST /api/v1/repositories/{repository_id}/train` 发起训练
- **THEN** 请求不会返回 403 `QUOTA_EXCEEDED`
- **AND** 请求继续走训练数据、配置与并发控制等校验

#### Scenario: 仓库与数据集配额仍然生效

- **WHEN** 某账号的仓库数或数据集数达到 `quota_max_repositories` / `quota_max_datasets` 配置上限
- **THEN** 创建仓库或上传数据集仍返回 403 `QUOTA_EXCEEDED`
- **AND** 该次拒绝不产生副作用

## ADDED Requirements

### Requirement: 训练不受资源数量配额限制

系统 MUST NOT 对账号名下的仓库、数据集或模型记录数量设置固定上限，也不得因数量达到某个阈值而拒绝训练请求；训练请求只按训练自身的数据、配置与并发控制校验处理。

#### Scenario: 资源数量很多时仍可发起训练

- **WHEN** 某账号名下已有大量仓库、数据集与模型记录，并调用 `POST /api/v1/repositories/{repository_id}/train` 发起训练
- **THEN** 请求不会因资源数量配额被拒绝，也不返回 `QUOTA_EXCEEDED` 错误码
- **AND** 请求继续走训练数据、配置与并发控制等校验
