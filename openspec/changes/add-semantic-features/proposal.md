## Why

Kamei 14 维只刻画了变更的规模、分散度与开发者经验，丢掉了代码本身的语义。课程要求引入代码深层语义特征，本变更用代码预训练模型对提交变更提取语义向量，并与专家特征拼接，为「专家 vs 专家 + 语义」的对比实验提供第二类特征集。

## What Changes

- 向 `feature-engineering` 能力域**新增**两项需求：代码语义特征提取（含超长截断与一次计算后复用）、特征集类型的标识（`kamei14` / `kamei14+semantic`）。
- 语义向量写入 `feature_vector.semantic_vector`，与 14 维特征保存在同一记录。
- 确立「语义特征一次推理后复用，重复训练不得重复调用预训练模型」的成本约束。

## Capabilities

### New Capabilities
- 无

### Modified Capabilities
- `feature-engineering`: 新增代码语义特征提取、特征集类型的标识两项需求

## Impact

- 开始写入 `feature_vector.semantic_vector` 与 `feature_set` 字段。
- 引入代码预训练模型依赖（离线分析层，模型权重不入库）。
- 为 `add-model-suite` 的两类特征集对比实验提供输入。
- 语义特征提取耗时不计入 NF-1 性能时限，单独计时（由 `harden-delivery-and-performance` 验证）。
