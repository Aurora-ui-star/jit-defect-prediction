## Why

验收图（图 1「一个典型的机器学习系统是什么样的？」）把预处理拆成四个便签：重复样本删除、缺失值处理、不一致样本删除、归一化处理。前两项已实现，后两项原先没有：`resolve_inconsistent` 只写一条注释、不改数据（`backend/app/services/cleaning.py`），样本统计里的 `inconsistent` 恒为 0；归一化则完全缺失，训练直接吃原始量纲——`LA`/`LT` 这类计数特征取值可达上千，`f8_fix` 只有 0/1，逻辑回归与深度模型的系数因此被量纲主导。

补齐后又发现一个问题：清洗页的「归一化处理」步骤只拟合一份区间用于展示，训练并不会复用它（训练必须只由训练集拟合，否则用测试集拟合造成泄漏），于是页面上有一个勾了也不影响训练的步骤，容易误解。因此本变更最终定稿为：**归一化只保留在训练链路，清洗页不再提供该步骤**。

## What Changes

- `resolve_inconsistent` 真正生效：以 **14 维特征元组**为键，找出「特征完全相同、标注却相反」的样本组（标签噪声），把整组标记为排除（`is_excluded`，清洗口径是标记而非物理删除），并把涉及的样本数写进清洗记录；`sample-stats` 的 `inconsistent` 改为真实计数，不再是常量 0。
- 训练链路接入归一化：按**训练集**拟合 min-max 区间，同时变换训练集与测试集（避免用测试集拟合造成泄漏），并把拟合区间写进 `model_run.config["normalization"]`。
- 推理链路复用同一组区间：预测阶段从模型 config 读取区间后变换特征，保证训练与推理同量纲；旧模型（config 中没有该键）不做变换，行为不变。
- 清洗页只保留三项真正会改变训练样本的步骤（去重、缺失、冲突标注）；原先的「归一化处理」步骤与 `cleaning_run.normalization` 列一并移除，迁移 `0023_drop_cleaning_normalization` 删除该列。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `repository-analysis`: 不一致标注从「只记录」变为「排除样本」，并要求训练与推理使用同一组归一化参数；清洗步骤仍为三项。
- `web-console`: 数据集页的清洗区展示三项步骤与冲突标注前后计数，不再展示归一化统计。

## Impact

- 后端：`backend/app/services/cleaning.py`、`backend/app/models/cleaning_run.py`、`backend/app/api/v1/endpoints/samples.py`、新增 `backend/app/offline/normalization.py`、`backend/app/services/training_batches.py`、`backend/app/offline/pipeline.py`、`backend/app/services/prediction_run.py`、新增迁移 `0023_drop_cleaning_normalization.py`。
- 前端：`frontend/src/pages/DatasetPage.tsx`、`frontend/src/api/samples.ts`、`frontend/src/styles/pages.css` 及对应测试。
- 不改变：清洗「标记而非删除」的口径；深度模型内部原有的标准化（`backend/app/offline/deep_models.py` 的 StandardScaler）保留——在已归一化的特征上再做标准化不改变排序，也不影响 AUC。
