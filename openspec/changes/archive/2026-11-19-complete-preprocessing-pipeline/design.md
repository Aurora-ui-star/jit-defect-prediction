## Context

验收图 1 的预处理环节有四个便签：重复样本删除、缺失值处理、不一致样本删除、归一化处理。现状：

- 去重与缺失处理已实现，且清洗采用「标记而非删除」：`FeatureVector.is_duplicate` / `is_excluded` 两个标记，训练与预测只取未被排除的样本。
- `resolve_inconsistent` 原是空操作：注释写明「当前没有冲突标注来源，只记录该步骤，不改动数据」，`compute_stats` 里 `inconsistent` 恒为 0。真实可用的判定口径是标签噪声：14 维特征相同、标注却相反。
- 归一化原先完全缺失，训练直接使用原始量纲。

实现过程中确认：归一化必须发生在训练链路（只由训练集拟合），而清洗页若也提供一次归一化，只能产出「诊断统计」、不参与训练，页面上会出现一个勾了也不影响结果的步骤。

## Goals

1. 让「不一致样本删除」产生实际效果，且冲突数可核对。
2. 补上归一化，并使训练与推理使用同一组参数（否则模型在推理时会失配）。
3. 清洗页只保留真正会改变训练样本的步骤，避免出现「勾了没用」的选项。

## Non-Goals

- 不改「标记而非物理删除」的口径——样本仍需可追溯、可回滚。
- 不引入 PCA / Relief 类特征提取与特征选择（属图 1 的另一组便签，不在本 change 范围）。
- 不改各类模型的内部实现；深度模型内部的 StandardScaler 保留。

## Decisions

### 决策 1：归一化用 min-max，不用 z-score

min-max 的区间是 `[0, 1]`，可直接把「归一化后取值落在区间内」讲清楚，也便于以「拟合区间」形式展示；z-score 的均值/标准差解释成本更高，而本项目特征是计数与比率，存在长尾但无极端离群（`f4_entropy`、`f14_nuc` 均为有界量）。

区间退化（某维最大值等于最小值，例如全仓库 `f8_fix` 都为 0）时，该维统一缩放到 0，不产生除零。

### 决策 2：归一化区间只在训练集上拟合，并随模型保存

若用全量样本拟合，测试集信息会通过 min/max 泄漏到训练过程，AUC 被系统性抬高，答辩时无法解释。因此：

- `backend/app/offline/normalization.py` 提供 `fit_bounds(feature_names, features)` 与 `scale_rows(feature_names, features, bounds)`；
- `backend/app/services/training_batches.py:_prepare` 先切分、再只用训练集拟合，然后同时变换训练集与测试集；
- 拟合结果写入 `model_run.config["normalization"] = {"method": "min-max", "features": {name: [min, max], ...}}`；
- `backend/app/offline/pipeline.py` 的 `_predicting` 与 `backend/app/services/prediction_run.py` 在打分前读模型 config 的同一组区间做变换；config 中没有该键（旧模型）时原样返回，保证历史模型仍可预测。

### 决策 3：移除清洗页的归一化步骤，归一化只保留在训练链路

清洗页的归一化只能按全量样本拟合一份区间用于展示，而训练必须只用训练集拟合，两份区间天然不是同一个对象。保留它会造成两个问题：页面上有一个勾了不改变任何结果的选项；用户会误以为训练复用了这份区间。

因此 `CLEANING_STEPS` 固定为三项（去重、缺失、冲突标注），`cleaning_run.normalization` 列随迁移 `0023_drop_cleaning_normalization` 删除。归一化的唯一实现留在训练链路：区间由训练集拟合、随模型保存、推理复用。

### 决策 4：不一致标注 = 特征相同、标注相反（标签噪声）

首先澄清口径：这里要处理的是**标签噪声**，不是「同一个提交被两个来源标成相反结论」。后者在本系统里几乎不可能发生——上传数据集来自公开数据集，commit hash 与本地仓库提交天然匹配不上；把它当成冲突，这一步等于永远空转。

真正会导致「不一致」的是：两条样本的 14 维特征完全相同，一条被标成缺陷、另一条被标成无缺陷。同样的代码度量却给出相反结论，说明至少一条标注不可信，因此整组都排除（`FeatureVector.is_excluded = True`），并把涉及的**样本数**写进清洗记录、计入 `sample-stats.inconsistent`。

判定以 14 维特征元组为键，只考虑已标注且特征完整的样本；与「去重」的区别是：去重保留最早一条，不一致标注整组都删。

### 决策 5：清洗步骤顺序固定为去重 → 缺失 → 冲突

`CLEANING_STEPS` 的顺序即执行顺序。冲突标注放在最后：它只决定样本是否被排除，不影响标签本身。

## Risks

- 归一化改变特征取值，已训练模型的预测若读取旧 config（无 normalization）不受影响，但**新训练模型必须走新链路**；若有代码路径绕过 `model_run.config` 直接打分，会与训练失配。已核对两条预测路径（pipeline 的 PREDICTING 阶段、`services/prediction_run.py`）都从模型记录取特征集与 config。
- 冲突排除会让可用样本变少；小仓库可能因此跌破 `MIN_TEST_POSITIVES = 15`。此时训练接口返回 `INSUFFICIENT_LABELED_SAMPLES` 并说明原因，属预期行为。
- 删列迁移在 SQLite 上需 `batch_alter_table` 重建表；MySQL 直接 DROP COLUMN。两条链都已实测升降级。
