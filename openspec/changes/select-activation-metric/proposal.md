## Why

训练完成后的生效模型一直按 **AUC** 选。AUC 衡量整体排序能力，但风险列表已经有「审查效率（effort-aware）」排序，在该场景下更该看 Popt / Recall@20%LOC——一个 AUC 略低、Popt 明显更高的模型反而更适合有限审查预算。

4 仓库 × 3 切分的评估里，AUC 与 Popt 的排序并不总一致：随机森林 AUC 0.766、Popt 0.358，而朴素贝叶斯 AUC 0.704、Popt 0.482。固定按 AUC 会把「审查收益更高」的模型挡在生效位之外。

## What Changes

- 训练请求（仓库训练、全局模型）增加可选 `selection_metric`：`auc`（默认）| `popt`；
- 训练完成登记生效模型时按该口径比较；Popt 缺失（历史记录 / 未计算）时回落到 AUC，保持旧行为；
- 训练页增加「最优模型口径」选择，默认 AUC；
- 离线分析管线的 `PipelineConfig` 同步支持该口径；
- 不新增数据库字段、不新增迁移；评估指标不受影响。

## Capabilities

### New Capabilities

- 无

### Modified Capabilities

- `model-training`：最优模型登记允许按 AUC 或 Popt 选择

## Impact

- 后端：`services/model_runs.py` 的选优逻辑、`training_batches.validate_config`、`global_model`、`offline/pipeline`、训练接口请求体。
- 前端：`api/training.ts` 类型与训练页表单；`selection_metric` 持久化在本地设置。
- 兼容性：默认 `auc`，既有调用与历史批次的行为不变。
- 依赖：不新增。
