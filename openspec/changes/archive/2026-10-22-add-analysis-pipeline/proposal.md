## Why

离线层的各个模块都已实现：仓库接入与解析（`add-repo-ingestion`）、SZZ 缺陷标注与样本组装（`add-szz-labeling`）、Kamei 14 维与语义特征（`add-kamei-features` / `add-semantic-features`）、8 种模型与评估（`add-model-suite`）。但**没有任何东西把它们串起来**——worker 目前只做「克隆 + 解析」，因此 `commit.is_defect_introducing`、`feature_vector`、`model_run`、`prediction` 都不会被填充，风险列表拿不到数据。

本变更交付「一次分析任务从解析到出预测」的**管线编排**：让接入一个仓库后，系统能自动走完全链路并把结果写入数据库。

## What Changes

- 新增 `analysis-pipeline` 能力规格：管线的**执行顺序**、**阶段回报**与**失败定位**。
- 定义管线步骤协议（名称 / 是否启用 / 执行），可选步骤（语义特征、训练、预测）由配置控制。
- 为 `repository` 增加 `stage` 字段（迁移），并在 API-02 响应中返回当前阶段。
- 在 worker 中按顺序执行：解析 → 缺陷标注 → 专家特征 → 语义特征 → 样本组装 → 训练 → 预测。
- 任一步骤失败时置 `FAILED` 并记录失败阶段，已完成步骤的数据保留；重试靠既有幂等键保证不重复。

## Capabilities

### New Capabilities
- `analysis-pipeline`: 分析管线的执行顺序、阶段回报与失败定位

### Modified Capabilities
- 无（各步骤的行为契约已分别属于 `repository-analysis`、`feature-engineering`、`model-training`、`prediction-explanation`；本变更只负责编排，不改变它们的行为）

## Impact

- **新增迁移**：`repository.stage`（当前阶段），API-02 响应增加该字段（向后兼容）。
- **依赖**：`11.7`（训练与落库）依赖 `add-model-suite` 的 `5.5`；`11.8`（预测生成）依赖 `add-baseline-prediction` 的 `6.1`/`6.4`/`6.6`。这两步完成前，管线可先交付 `11.1`–`11.6` 与 `11.9`，训练/预测步骤保持关闭。
- **性能**：管线会显著拉长单任务耗时（尤其语义特征与训练），NF-1 的 10 分钟口径仍按「解析 + 14 维 + 预测」计，语义特征单独计时。
- **数据量**：对 2000 提交的仓库，一次完整管线会写入约 2000 条特征与预测，需关注批量写入耗时（`10.8` 已覆盖测量）。
