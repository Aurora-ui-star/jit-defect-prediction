# 移除模型数量配额

## Why

多租户配额体系中曾对每个账号的模型记录数设置 200 条上限，并在发起训练前检查。
该上限会误伤正常使用：计数包含全局模型与已软删除模型，演示账号已有 208 条模型记录
（其中 75 条已软删除）就被 `QUOTA_EXCEEDED` 拦截，无法继续训练。用户确认不再需要
模型数量上限，要求彻底移除该限制。

## What Changes

- 删除训练接口发起前的 `ensure_model_quota` 检查，模型数量不再限制训练。
- 删除 `quotas.py` 中的 `_count_models`、`ensure_model_quota` 及相关导入。
- 删除 `Settings.quota_max_models` 与 `.env.example` 的 `JIT_QUOTA_MAX_MODELS`。
- 保留仓库、数据集的每账号配额不变。
- 同步修正 `openspec/changes/add-audit-and-quota` 中关于模型配额的描述，避免
  后续归档重新引入该行为。
- 补一条回归测试：账号名下有大量模型记录时，训练请求不会因模型数量被拒绝。

## Capabilities

- 修改 `model-training`：新增「训练不受模型数量配额限制」需求。
- 保留 `audit-and-quota` 中仓库与数据集配额，移除模型配额部分。

## Impact

- 代码：`backend/app/services/quotas.py`、`backend/app/api/v1/endpoints/training.py`、
  `backend/app/core/config.py`、`.env.example`。
- 测试：`backend/tests/test_api_training.py`。
- 规范：`openspec/changes/remove-model-quota/specs/model-training/spec.md` 与
  `openspec/changes/add-audit-and-quota/` 中相关描述。
- 不需要数据库迁移；历史模型记录与清理策略 `KEEP_PER_GROUP` 保持不变。
