## 1. 特征集枚举与查询

- [x] 1.1 `FeatureSet` 新增 `SEMANTIC = "semantic"`
- [x] 1.2 查询层把 `semantic` 映射到 `kamei14+semantic` 存储视图
- [x] 1.3 `input_feature_names` 对 `semantic` 返回 `s0..sN`

## 2. 训练与预测

- [x] 2.1 A1 训练：仅语义时模型输入只有语义列，effort 仍取 LA/LD
- [x] 2.2 A6 预测：识别 `semantic` 模型并按语义列构建输入
- [x] 2.3 离线管线 `_samples` / `_predicting` 支持语义特征集
- [x] 2.4 缺少语义向量时不训练/不预测，给出可读原因
- [x] 2.5 解释归因按列序取语义向量（semantic-only 不能误用 14 维列）
- [x] 2.6 全局模型训练支持 `semantic` 特征集

## 3. 测试与验证

- [x] 3.1 仅语义训练：模型训练成功且 `feature_set=semantic`（同步批次用例）
- [x] 3.2 仅语义预测：`POST /predictions/run` 成功落预测
- [x] 3.3 回归：现有训练/预测/全局模型/对比测试全部通过
- [x] 3.4 ruff、OpenSpec 校验通过；CI 四项全绿（dev 0dbb6e0 四项 CI success）
