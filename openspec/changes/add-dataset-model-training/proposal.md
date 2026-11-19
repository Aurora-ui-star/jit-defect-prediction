# 用公开数据集独立训练模型

## Why

当前「上传数据集」只提供 `commit_hash + 标签` 两列，训练时必须与本仓库已算好的特征取交集才能用。这带来两个问题：

1. **公开数据集根本用不了**：Kamei JIT (2013) 等公开数据集自带 14 维 Kamei 特征与标签，但没有本仓库的真实提交哈希（只有项目内部的 `transactionid`），交集恒为 0，选了只会报「没有匹配样本」。
2. **概念被硬绑在一起**：数据集本来是独立的数据资产，现在却被当成「某个仓库的标签补丁」，训练页下拉里连只有元数据的数据集都会被列出来，用户无法分辨能不能用。

正确形态是两条独立的学习路径：仓库样本训练本仓库模型（已有），公开数据集训练通用模型（本变更新增）。数据集自带的特征与标签足以独立完成训练、评估与预测，不需要依附任何仓库。

## What Changes

- 新增「公开数据集训练」：直接用数据集自带的特征与标签训练模型，产出 `model_run`（跨仓库通用模型），复用现有训练批次查询、模型管理、预测与解释链路。
- 数据集加载器支持特征列与提交时间列：`CsvLayout` 增加 `feature_columns`、`date_column`，样本在内存中携带特征与时间，无需把 227k 行原始数据写进 `dataset_sample` 表。
- 内置 Kamei 数据集改为带特征的 CSV 布局（14 维 Kamei 特征 + `committed_at`）。
- **移除**「训练时用上传数据集的标签替换本仓库标签」这条路径：训练页的「样本标签来源」选择、后端按 `dataset_id` 取交集的分支、`uploaded_matched` 统计与相关测试一并删除。

## Capabilities

### New Capabilities

（无新增能力域）

### Modified Capabilities

- `model-training`：新增「公开数据集独立训练」需求；训练输入从「仅仓库样本」扩展为「仓库样本或数据集自带特征」。
- `dataset-upload`：删除「上传样本参与训练」需求，上传数据集不再作为仓库训练的标签来源。
- `web-console`：训练页移除「样本标签来源」，新增「公开数据集训练」入口。

## Impact

- 后端：`app/offline/datasets.py`（布局与样本解析）、`app/offline/builtin_datasets.py`（Kamei 布局）、新增 `app/services/dataset_model.py`、`app/api/v1/endpoints/models.py`（新增训练接口）、`app/services/training_batches.py`（删除 `dataset_id` 分支）、`app/api/v1/endpoints/training.py`（删除请求字段）、`app/core/errors.py`（新增错误码）。
- 前端：`src/pages/TrainingPage.tsx`、`src/api/models.ts`、`src/api/training.ts`、`src/api/datasets.ts`、`src/styles/pages.css`。
- 数据：`datasets/kamei2013_jit.csv` 增加 `committed_at` 与 14 个特征列（文件不入库，仍被 `.gitignore` 忽略）。
- 不涉及数据库结构变更（不新增表或列）。
