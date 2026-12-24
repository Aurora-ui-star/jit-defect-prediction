## Why

教师验收要求训练页提供三档特征集：**仅 Kamei 14 维**、**仅代码语义**、**两者组合**。
前端已把「代码语义」选项放出来（`semantic`），但后端 `FeatureSet` 只有 `kamei14` 与
`kamei14+semantic`，选择中间那档会直接返回 `TRAIN_CONFIG_INVALID: 未知特征集: semantic`。

语义向量本身已经入库（存在 `kamei14+semantic` 特征集的行里），缺的只是「只喂语义列」
这一条训练/预测路径。

## What Changes

- `FeatureSet` 新增 `SEMANTIC = "semantic"`，前端选择不再报未知特征集
- 训练（A1 训练批次）：语义特征集只用 `s0..sN` 作为模型输入，不喂 Kamei 14 维；
  归一化、切分、历史窗口、effort-aware 指标沿用现有口径（effort 仍取 LA/LD，但不作为模型输入）
- 预测（A6 跨仓库预测 / 离线管线预测）：识别 `semantic` 模型，输入列序为语义维度
- 解释归因与全局模型同步支持：归因输入按列序从语义向量取值（不能把 14 维专家列误当语义列），
  全局训练对 `semantic` 特征集也保留语义样本
- 查询层把 `semantic` 映射到 `kamei14+semantic` 的存储视图（语义向量只存在这一档）
- 缺少语义向量时按现有特征集不匹配逻辑处理，不训练/不预测并给出可读原因

## Capabilities

### New Capabilities

- `semantic-only-feature-set`：仅代码语义特征集的训练与预测

### Modified Capabilities

- 无

## Impact

- 接口：`POST /repositories/{id}/train` 的 `feature_set` 新增合法值 `semantic`；
  `POST /predictions/run` 支持 `semantic` 模型
- 数据：无迁移；语义向量复用 `feature_vector.semantic_vector`
- 前端：无需再改，原「代码语义」选项即可生效
- 测试：补充仅语义训练、仅语义预测、缺少语义向量三组用例
