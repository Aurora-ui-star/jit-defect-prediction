## Why

验收图（图 1「一个典型的机器学习系统是什么样的？」）把预处理拆成四个便签：重复样本删除、缺失值处理、不一致样本删除、归一化处理。前两项已实现，后两项没有：`resolve_inconsistent` 只写一条注释、不改数据（`backend/app/services/cleaning.py:120-121`），样本统计里的 `inconsistent` 恒为 0；归一化则完全缺失，训练直接吃原始量纲——`LA`/`LT` 这类计数特征取值可达上千，`f8_fix` 只有 0/1，逻辑回归与深度模型的系数因此被量纲主导。

这两项是老师在验收图里明确列出的预处理能力，缺任何一项，「数据清洗与预处理」都答不完整。

## What Changes

- 清洗步骤由三项扩为四项，新增 `normalize`（min-max 归一化）；`cleaning_run` 新增 `normalization` 记录（JSON），保存每一维的拟合区间与归一化前后的均值/标准差，供数据集页展示「归一化前后统计」。
- `resolve_inconsistent` 真正生效：以提交哈希为键汇集 SZZ 标签与所有上传数据集的标签，出现同一提交被标注成相反结论时，把该样本标记为排除（`is_excluded`，清洗口径是标记而非物理删除），并把冲突数写进清洗记录；`sample-stats` 的 `inconsistent` 改为真实计数，不再是常量 0。
- 训练链路接入归一化：按**训练集**拟合 min-max 区间，同时变换训练集与测试集（避免用测试集拟合造成泄漏），并把拟合区间写进 `model_run.config["normalization"]`。
- 推理链路复用同一组区间：预测阶段从模型 config 读取区间后变换特征，保证训练与推理同量纲；旧模型（config 中没有该键）不做变换，行为不变。
- 前端数据集页增加「归一化处理」选项，并在清洗结果里展示归一化前后的均值/标准差对比表。
- 迁移 `0019_cleaning_normalization` 为 `cleaning_run` 增加 `normalization` 列。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `repository-analysis`: 清洗步骤新增归一化，不一致标注从「只记录」变为「排除样本」，并要求训练与推理使用同一组归一化参数。
- `web-console`: 数据集页的清洗选项与结果展示增加归一化前后统计。

## Impact

- 后端：`backend/app/services/cleaning.py`、`backend/app/models/cleaning_run.py`、`backend/app/api/v1/endpoints/samples.py`、新增 `backend/app/offline/normalization.py`、`backend/app/services/training_batches.py`、`backend/app/offline/pipeline.py`、`backend/app/services/prediction_run.py`、`backend/app/offline/metrics.py`（不改，仅确认无牵连）、新增 `backend/alembic/versions/0019_cleaning_normalization.py`。
- 前端：`frontend/src/pages/DatasetPage.tsx`、`frontend/src/api/samples.ts`、`frontend/src/styles/pages.css` 及对应测试。
- 不改变：清洗「标记而非删除」的口径；深度模型内部原有的标准化（`backend/app/offline/deep_models.py` 的 StandardScaler）保留——在已归一化的特征上再做标准化不改变排序，也不影响 AUC。
