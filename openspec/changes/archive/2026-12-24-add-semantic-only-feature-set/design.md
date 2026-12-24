## Context

- 语义向量由管线 `_semantic` 阶段写入 `feature_vector.semantic_vector`，该行特征集为
  `kamei14+semantic`（`save_features` 的既有口径）。
- 训练批次 `_sample_from_row` 会把 14 维与语义列一起放进 `Sample.features`；
  `_feature_names` 决定模型输入列序。
- 预测 `input_feature_names(feature_set, semantic_dim)` 决定模型输入矩阵。

## Decisions

### D1：`semantic` 是「输入列序」而不是新的存储格式

不新增数据库列、不迁移历史数据。查询层把 `semantic` 映射到 `kamei14+semantic` 行，
训练/预测时只挑 `s0..sN` 作为输入；14 维仍保留在样本里，仅用于 effort-aware 指标
（LA/LD）和可追溯，不进入模型。

### D2：样本要求必须带语义向量

`_sample_from_row(..., with_semantic=True)` 已会丢弃没有语义向量的样本；
仅语义训练时沿用该过滤，因此「只算过 14 维」的仓库会得到 `INSUFFICIENT_LABELED_SAMPLES`，
而不是拿全 0 列训练。

### D3：离线管线同步支持

- `_samples` 在 `feature_set ∈ {semantic, kamei14+semantic}` 时都附加语义列并记录维度；
- `_predicting` 对 `semantic` 模型用语义列做输入；
- 若管线配置不是语义特征集、但生效模型是语义模型，会因 `semantic_dim` 为空跳过预测并写 note，
  与现有组合特征集行为一致。

## Risks

- 仅语义模型（768 维输入）在深度模型上训练更慢，测试用 4 维小向量覆盖逻辑。
- 解释/定位模块已把语义维度聚合为「代码语义」一项，仅语义模型的风险因素列表只会有这一项，
  属于预期展示，不是数据丢失。
