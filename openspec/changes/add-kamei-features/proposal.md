## Why

模型无法直接吃提交元数据，必须先把每次提交转成可比较的数值特征。Kamei 14 维变更度量元是即时缺陷预测领域公认的专家特征集，本变更交付这条「提交元数据 → 数值特征」的映射，它是 MVP 链路的中间一环。

## What Changes

- 引入 `feature-engineering` 能力规格：Kamei 14 维变更度量元计算。
- 实现特征幂等落库（同一提交重复计算不产生重复行）。
- 实现 FIX 特征所需的修复型提交判定（关键词启发式；完整 SZZ 回溯由 `add-szz-labeling` 引入）。

## Capabilities

### New Capabilities
- `feature-engineering`: Kamei 14 维变更度量元计算

### Modified Capabilities
- 无

## Impact

- 归档后 `openspec/specs/feature-engineering/` 生效。
- 写入 `feature_vector` 表。
- 依赖 `add-repo-ingestion` 已落库的提交元数据。
- **不在本期交付**：样本与标签组装、按时间顺序切分（需缺陷标签，由 `add-szz-labeling` 引入）、代码深层语义特征、特征集标识、样本集导出。
