## Why

有了 14 维特征之后，评审员真正要看到的是「哪几次提交风险高」。本变更把特征变成 0 到 1 的缺陷概率并映射为风险等级，是 MVP 链路的最后一环，也是后续归因解释与前端展示的数据来源。

## What Changes

- 引入 `prediction-explanation` 能力规格：缺陷概率与风险等级映射、预测结果与模型记录的对应关系与幂等。
- **加载离线训练好的模型权重并批量推理**产出概率——MVP 按需求文档口径使用**离线预训练模型**，不在线训练；模型训练与完整模型族由 `add-model-suite` 引入。
- 实现概率到风险等级的映射（≥0.7 高 / ≥0.3 中 / <0.3 低，边界归入较高等级）。
- 实现预测结果幂等（提交 + 模型唯一），并保证只返回当前生效模型的预测结果。

## Capabilities

### New Capabilities
- `prediction-explanation`: 缺陷概率与风险等级、预测结果与模型的对应关系

### Modified Capabilities
- 无

## Impact

- 归档后 `openspec/specs/prediction-explanation/` 生效。
- 写入 `prediction` 表，成为风险列表与提交详情的读数据源。
- 依赖一份离线训练好的模型权重（体积大，**不入库**，按需离线获取）。
- **不在本期交付**：任何模型训练（`add-model-suite`）、风险因素归因与自然语言说明（`add-risk-explanation`）。
