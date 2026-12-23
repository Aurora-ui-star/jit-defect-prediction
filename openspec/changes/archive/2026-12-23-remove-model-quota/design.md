# 设计：移除模型数量配额

## 背景

现有配额由 `app/services/quotas.py` 提供，仓库、数据集、模型三类各有一个 `Settings`
配置。模型配额在 `POST /repositories/{repository_id}/train` 中调用
`ensure_model_quota`，按「本人 + 全局（owner_id IS NULL）」的模型记录数判断，
而且没有排除 `deleted_at` 不为空的记录。

## 决策

1. **只移除模型数量限制，不动仓库 / 数据集配额。**
   - 仓库与数据集配额对应的是用户可见资源，保留防滥用作用。
   - 模型训练可以由用户主动清理，且 `model_cleanup` 已有按组保留 3 个的自动清理策略，
     再叠加 200 条硬上限没有业务必要。

2. **彻底删除相关配置与函数，不保留隐藏开关。**
   - 删除 `Settings.quota_max_models`、`.env.example` 的 `JIT_QUOTA_MAX_MODELS`、
     `ensure_model_quota` 与 `_count_models`。
   - 训练接口删除对应 import 与调用；不再存在 `403 QUOTA_EXCEEDED` 的模型数量路径。
   - 错误码 `QUOTA_EXCEEDED` 本身保留，供仓库、数据集配额使用。

3. **同步历史提案文档。**
   - `openspec/changes/add-audit-and-quota/` 尚未归档，其中的 quota 需求仍包含「模型」；
     同步改为只覆盖仓库与数据集，防止后续归档时把已删除的模型上限重新写进主规格。

## 验证方式

- 后端最小回归：预置超过 200 条模型记录后调用训练接口，断言不再返回
  `QUOTA_EXCEEDED`（训练若无标签样本时以业务校验错误结束也可以接受，但不得因模型数
  被拒绝）。
- 用 `ruff check` / 定向 pytest 验证，不运行与本次改动无关的慢测试。
