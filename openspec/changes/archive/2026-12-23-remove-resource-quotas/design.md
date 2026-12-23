# 设计：移除仓库与数据集数量配额

## 现状

`backend/app/services/quotas.py` 提供 `ensure_repository_quota` 与 `ensure_dataset_quota`：按 `owner_id` 统计 `Repository` / `Dataset`（含 owner_id 为空的内置记录）数量，超过 `Settings.quota_max_repositories`（默认 20）或 `quota_max_datasets`（默认 20）时抛 403 `QUOTA_EXCEEDED`。创建仓库在 `backend/app/api/v1/endpoints/repositories.py` 校验，数据集导入与上传分别在 `backend/app/api/v1/endpoints/datasets.py` 校验。

## 决策

1. **彻底移除数量和配套定义**：删除整个 `quotas.py`、两处 import 与调用、`quota_max_repositories` / `quota_max_datasets` 配置、`.env.example` 两个环境变量、`ErrorCode.QUOTA_EXCEEDED` 及其 `HTTP_STATUS`、`ERROR_MESSAGES` 映射。不保留“设为 0 表示无限”之类兼容开关，避免看起来仍有限制。
2. **保留审计与训练并发限制**：`audit_log` 写入、审计查询、每账号并发训练上限 `training_max_per_owner` 及 `TRAINING_CONCURRENCY_LIMIT` 与资源数量配额无关，保持不变。
3. **无迁移**：不涉及表结构变更；已有仓库、数据集、模型记录原样保留。
4. **测试口径**：将原 `test_repository_quota_is_enforced` 改为验证大量已有仓库时仍能创建，并补数据集上传/导入不因已有数量被拒的回归测试；配置字段和错误码断言随之删除。
5. **文档同步**：更新 `openspec/changes/add-audit-and-quota`（移除配额需求与设计决策）、`docs/并发与多租户设计方案.md` 中配额落地状态，以及 `system_test` ST-042 用例预期为“超过原 20 个上限仍可接入”。

## 风险与放弃方案

- 放弃「仅调大默认值」：用户要求彻底去掉上限，保留配置字段仍会诱导继续设置限制。
- 放弃「对既有 403 错误码做兼容保留」：没有接口会再产生该错误码；保留死代码会违反“彻底删除”。
