## Why

MVP 阶段只有一个基线模型，无法回答「哪种模型更好」「加语义特征到底有没有用」这两个课程明确要求回答的问题。本变更交付完整模型族与评估体系，并用 effort-unaware 与 effort-aware 两类指标给出可比较的结论。

## What Changes

- 引入 `model-training` 能力规格：多类模型训练（≥2 类、合计 ≥8 种）、effort-unaware 与 effort-aware 两类评估指标、模型评估结果查询、最优模型登记与生效。
- 实现经典机器学习模型（逻辑回归 / 随机森林 / XGBoost / 朴素贝叶斯）与深度学习模型（DNN / LSTM / CNN / Transformer），并隔离单个模型的训练失败。
- 实现 API-06「查询模型评估结果」。
- 确立「仅当新模型 AUC 优于当前生效模型才替换」的生效策略。

## Capabilities

### New Capabilities
- `model-training`: 多类模型训练、两类评估指标、模型评估结果查询、最优模型登记与生效

### Modified Capabilities
- 无

## Impact

- 归档后 `openspec/specs/model-training/` 生效。
- 写入 `model_run` 表；「当前生效模型」成为预测查询的过滤依据。
- 依赖 `add-kamei-features` 的样本集与 `add-semantic-features` 的特征集标识。
- 不在本期交付：增量更新模型、两类特征集的对比实验（由 `add-incremental-and-comparison` 引入）。
