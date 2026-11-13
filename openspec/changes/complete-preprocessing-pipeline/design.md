## Context

验收图 1 的预处理环节有四个便签：重复样本删除、缺失值处理、不一致样本删除、归一化处理。现状：

- 去重与缺失处理已实现，且清洗采用「标记而非删除」：`FeatureVector.is_duplicate` / `is_excluded` 两个标记，训练与预测只取未被排除的样本。
- `resolve_inconsistent` 是空操作：`backend/app/services/cleaning.py:120-121` 的注释写明「当前没有冲突标注来源，只记录该步骤，不改动数据」，`compute_stats` 里 `inconsistent` 恒为 0（第 77 行）。但自 B5 起上传数据集可以覆盖 SZZ 标签，冲突标注已经真实存在。
- 归一化完全缺失：`CLEANING_STEPS` 只有三项，训练直接使用原始量纲。

## Goals

1. 让「不一致样本删除」产生实际效果，且冲突数可核对。
2. 补上归一化，并使训练与推理使用同一组参数（否则模型在推理时会失配）。
3. 在清洗记录里留下归一化前后的统计，供数据集页展示。

## Non-Goals

- 不改「标记而非物理删除」的口径——样本仍需可追溯、可回滚。
- 不引入 PCA / Relief 类特征提取与特征选择（属图 1 的另一组便签，不在本 change 范围）。
- 不改各类模型的内部实现；深度模型内部的 StandardScaler 保留。

## Decisions

### 决策 1：归一化用 min-max，不用 z-score

min-max 的区间是 `[0, 1]`，可直接把「归一化后取值落在区间内」讲清楚，也便于在页面上以「拟合区间」形式展示；z-score 的均值/标准差解释成本更高，而本项目特征是计数与比率，存在长尾但无极端离群（`f4_entropy`、`f14_nuc` 均为有界量）。

区间退化（某维最大值等于最小值，例如全仓库 `f8_fix` 都为 0）时，该维统一缩放到 0，不产生除零。

### 决策 2：归一化区间只在训练集上拟合，并随模型保存

若用全量样本拟合，测试集信息会通过 min/max 泄漏到训练过程，AUC 被系统性抬高，答辩时无法解释。因此：

- `backend/app/offline/normalization.py` 提供 `fit_bounds(feature_names, features)` 与 `scale_rows(feature_names, features, bounds)`；
- `backend/app/services/training_batches.py:_prepare` 先切分、再只用训练集拟合，然后同时变换训练集与测试集；
- 拟合结果写入 `model_run.config["normalization"] = {"method": "min-max", "features": {name: [min, max], ...}}`；
- `backend/app/offline/pipeline.py` 的 `_predicting` 与 `backend/app/services/prediction_run.py` 在打分前读模型 config 的同一组区间做变换；config 中没有该键（旧模型）时原样返回，保证历史模型仍可预测。

### 决策 3：清洗记录里的区间是「诊断口径」，不是训练口径

`cleaning_run.normalization` 记录的是按当前**全量未排除样本**拟合的区间与前后均值/标准差。它只用于展示「归一化这一步做了什么」，不参与训练。两处口径不同是刻意的：训练必须防泄漏，展示必须覆盖全量才能看出整体分布变化。设计如此，页面上文案需写明「诊断口径」。

### 决策 4：不一致标注的处理方式是「排除」，不是「保留最新」

数据集页原有提示写「保留最新一条」，但标签来源之间没有时间先后语义（SZZ 是自动标注，上传 CSV 是人工标注），按时间挑一个会把标注噪声藏起来。既然验收图写的是「不一致样本删除」，就按删除处理：冲突提交的 `FeatureVector.is_excluded = True`，训练与预测都不再用它，冲突数写进清洗记录并计入 `sample-stats.inconsistent`。

冲突判定以 `commit_hash` 为键：收集 `Commit.is_defect_introducing`（SZZ，非 NULL 时）与所有 `DatasetSample.is_defect_introducing`（仅该仓库已解析出的提交），标签集合大小 > 1 即为冲突。

### 决策 5：清洗步骤顺序固定为去重 → 缺失 → 冲突 → 归一化

`CLEANING_STEPS` 的顺序即执行顺序。归一化必须最后执行：前置步骤决定哪些样本被排除，归一化区间要在排除后的集合上计算。

## Risks

- 归一化改变特征取值，已训练模型的预测若读取旧 config（无 normalization）不受影响，但**新训练模型必须走新链路**；若有代码路径绕过 `model_run.config` 直接打分，会与训练失配。已核对两条预测路径（pipeline 的 PREDICTING 阶段、`services/prediction_run.py`）都从模型记录取特征集与 config。
- 冲突排除会让可用样本变少；小仓库可能因此跌破 `MIN_TEST_POSITIVES = 15`。此时训练接口返回 `INSUFFICIENT_LABELED_SAMPLES` 并说明原因，属预期行为。
- 迁移只加一列 JSON，SQLite 与 MySQL 都支持；旧记录 `normalization` 为 NULL，页面按「无归一化数据」处理。
