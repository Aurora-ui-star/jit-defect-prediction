## Why

多租户隔离（P0）解决了「看不到别人的数据」，但仍留下运营层面的空白：出了问题查不到谁在什么时候改了什么；审计需要统一的落点，否则每个接口各自实现一套，行为会漂移。

## What Changes

- 新增 `audit_log` 表与 `app/services/audit.py`：记录资源创建、删除、阈值调整、训练发起等关键动作，**追加写、不修改、不删除**。
- 新增 `GET /api/v1/audit-logs`：只返回本人记录，支持按动作过滤与分页。
- 在 `repositories` / `datasets` / `models` / `training` 四个接口族接入审计。
- 资源数量配额已按后续需求 `remove-resource-quotas` 全部移除，不再检查仓库、数据集或模型的数量上限。

## New Capabilities

- `audit-and-quota`：审计留痕与每账号配额。

## Impact

- 新增表 `audit_log`（迁移 `0031_audit_log`）与查询接口；后端接口在写路径上多一条审计写入。
- 审计写入失败不影响业务（异常被吞掉并记日志），避免因为日志问题阻断正常操作。
- 资源数量配额已移除，不再有仓库 / 数据集 / 模型数量上限。
