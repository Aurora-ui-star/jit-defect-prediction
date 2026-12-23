# audit-and-quota Specification

## Purpose
让多租户系统在「看得见」之外还能「查得到」：关键写操作留下不可篡改的审计记录，按账号边界记录操作者、动作、目标与时间，便于事后追溯与责任认定。

## Requirements

### Requirement: 关键写操作必须留痕

系统 SHALL 在创建仓库、删除仓库、调整缺陷阈值、发起训练、导入或上传数据集、删除数据集、删除模型时写入一条审计记录；记录 MUST 包含操作者、动作名、目标类型与目标标识，MAY 包含动作细节（如阈值、模型类型）。

#### Scenario: 创建仓库后可以查到记录

- **WHEN** 用户 `alice` 通过 `POST /api/v1/repositories` 接入一个仓库
- **THEN** 审计表新增一条 `owner_id = alice`、`action = repository.create`、`target_type = repository` 的记录
- **AND** 记录 `detail` 中包含该仓库的 `url`

#### Scenario: 调整阈值后可以查到记录

- **WHEN** 用户把缺陷阈值从 0.5 改为 0.7
- **THEN** 审计表新增一条 `action = threshold.update` 的记录
- **AND** 记录 `detail.threshold` 等于 `0.7`

#### Scenario: 删除仓库留下删除记录

- **WHEN** 用户删除自己的仓库
- **THEN** 审计表新增一条 `action = repository.delete` 的记录
- **AND** 记录 `detail` 中包含随仓库删除的模型数量

### Requirement: 审计记录只能按账号查询

系统 SHALL 只向调用方返回其本人的审计记录；查询接口 MUST 支持按 `action` 过滤与分页，且 MUST NOT 允许跨账号检索。

#### Scenario: 看不到别人的审计记录

- **WHEN** `bob` 请求 `GET /api/v1/audit-logs`，而只有 `alice` 做过写操作
- **THEN** 返回的 `total` 为 0，`items` 为空数组

#### Scenario: 按动作过滤

- **WHEN** `alice` 请求 `GET /api/v1/audit-logs?action=threshold.update`
- **THEN** 只返回 `action` 为 `threshold.update` 的记录
