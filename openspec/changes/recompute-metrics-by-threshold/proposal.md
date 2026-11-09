## Why

《项目要求》图 3⑥ 要求风险评估指标能随「用户设置的风险阈值」变化，而现状是：

1. 训练时用**固定 0.5** 阈值计算 F1 / Precision，结果直接写进 `model_run`；
2. A3 已经支持按仓库配置 `threshold_high` / `threshold_medium`，但改阈值只重分级存量 `prediction` 的 HIGH/MEDIUM/LOW，**评估页的 F1 / Precision 纹丝不动**；
3. 曲线（ROC / PR）也没有留存测试集打分，无法在阈值变化后重算。

本变更把「测试集打分」留档，让评估指标按仓库当前阈值实时重算，使「阈值从 0.7 调到 0.5 后 F1 / Precision / Recall 跟着变」这一验收可达成。

## What Changes

- `model_run` 增加 `test_scores`（JSON，可空），训练时写入测试集的 `labels` 与 `scores`；经典与深度、本仓库与全局两条训练路径都写。
- 新增 `app/services/model_metrics.py`：按「仓库当前 `threshold_high`」重算 F1 / Precision / **Recall**；全局模型取全局默认阈值。阈值变化无需迁移存量数据，读时即生效。
- `GET /models` 的评估指标改为读时重算，并新增 `recall`、`threshold` 两个字段；旧模型（无 `test_scores`）回落到训练时存下的 0.5 口径值，`threshold` 返回 `null`，避免把「没有打分」误报成「按当前阈值算出的值」。
- `effort_unaware_metrics` 增加 `recall` 输出（混淆矩阵已有，补一个比值）。
- 评估页增加「Recall（按阈值）」列，与既有 Recall@20%LOC 区分。

## Capabilities

### New Capabilities

- 无

### Modified Capabilities

- `model-training`：新增「评估指标随风险阈值重算」需求

## Impact

- 后端：`app/models/model_run.py` 加列 + alembic 迁移 `0018_model_run_test_scores`；`training_batches` / `global_model` 写 `test_scores`；新增 `services/model_metrics.py`；`offline/metrics.py` 补 `recall`；`endpoints/models.py` 读时重算。
- 前端：`api/models.ts` 类型加 `recall` / `threshold`；评估页加一列。
- 数据：新列可空，历史记录不受影响；`test_scores` 只存测试集（约占全量 20%）的标签与概率，单条模型约几十 KB。
- 审计口径：`model_run.f1` 等列仍保留训练时的 0.5 口径值，供追溯「训练那一刻」的表现；评估页展示的是按当前阈值重算的值。
- 依赖：不新增。
