# 移除仓库与数据集数量配额

## Why

模型数量配额已经移除，账号级配额体系目前只剩仓库 20 个、数据集 20 个两项上限。这两个上限同样会在正常使用中被历史仓库、内置数据集和上传记录堆满，导致接入新仓库或导入新数据集被 403 `QUOTA_EXCEEDED` 拒绝；用户明确要求不再保留这两类配额。

## What Changes

- 删除 `backend/app/services/quotas.py` 以及仓库创建、数据集导入/上传路径上的配额检查。
- 删除 `Settings.quota_max_repositories`、`Settings.quota_max_datasets`、`.env.example` 中的对应环境变量，以及 `QUOTA_EXCEEDED` 错误码及其状态映射、默认文案。
- 更新 `model-training`、`repository-analysis`、`dataset-upload` 规范：不再存在任何仓库/数据集/模型数量上限。
- 补充“超过原上限仍可创建/上传”的回归测试，并同步未归档的 `add-audit-and-quota` 规范、设计、任务和系统测试用例 ST-042。
- 更新多租户设计文档中关于配额落地状态的描述。

## Capabilities

- Modified: `model-training`：训练不受资源数量配额限制，不再保留「仓库与数据集配额仍然生效」场景。
- Added: `repository-analysis`：仓库接入不受数量配额限制。
- Added: `dataset-upload`：数据集上传与导入不受数量配额限制。

## Impact

- 后端：删除配额服务、两处接口调用、两项配置和 `QUOTA_EXCEEDED` 错误码；无数据库迁移。
- 测试与文档：回归测试改为验证超过原上限仍可成功；更新 `add-audit-and-quota` 相关文档与 `system_test` 中 ST-042 的预期。
