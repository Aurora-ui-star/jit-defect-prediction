## Why

缺陷阈值从「三档 0.7/0.3」改为「二分类 0.5，可按仓库覆盖」之后，暴露了一个口径漏洞：F1、Precision、MCC 是训练时按 0.5 算出来的，用户把仓库阈值改成 0.8 后，风险列表的结论变了，评估页的指标却还是旧的——同一个人在同一页面上看到两套互相矛盾的「缺陷」定义。

同时评估页还缺两块本来就该有的能力：指标列固定 6 个、勾选能力只做在后端（`?metrics=`）与模型管理页；模型列表把全局模型过滤掉了，用全局模型兜底的仓库在评估页看不到自己实际在用的模型。

这正是原计划里挂着的 C8「指标随阈值重算」，也是验收图 1「性能评价」与图 3 ⑥「设置缺陷阈值、选择性能指标、展示数值」的完整口径。

## What Changes

- 阈值变更后按新阈值重算受影响模型的 F1、Precision、Recall、MCC 并落库；AUC 与 effort-aware 指标（Recall@20%LOC、Popt）与阈值无关，保持训练时取值。
- `model_run` 新增 `recall` 与 `threshold` 两列：前者补齐四个 threshold-dependent 指标，后者记录该指标是在哪个阈值下算出来的，避免「指标有了、口径丢了」。
- 新增重算服务 `recompute_threshold_metrics(session, repository, threshold)`：按「该仓库已有的预测 + 提交真实标签」重算，覆盖所有在该仓库产出过预测的模型；`PUT /repositories/{id}/threshold` 返回新增的 `metrics_recomputed` 数量。
- `GET /models` 的指标键增加 `recall`，响应增加 `threshold` 字段；`?metrics=` 同步支持 `recall`。
- 评估页：指标列改为可勾选（默认全选，勾选变化时按 `?metrics=` 重新拉取），表格补「评估阈值」列，模型列表纳入全局模型并标注来源。
- 迁移 `0020_model_metric_threshold` 为 `model_run` 增加 `recall`、`threshold` 两列。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `model-training`: effort-unaware 指标由四项扩为五项（补 Recall），模型评估查询返回评估阈值，指标列过滤支持 `recall`，并新增「阈值变更后重算评估指标」。
- `web-console`: 评估页支持指标勾选、展示评估阈值，并把全局模型纳入对比。

阈值本身的口径（二分类 0.5、单列 `defect_threshold`）由进行中的 `switch-to-binary-defect-threshold` 负责，本 change 不重复修改 `risk-thresholds` 规范，只在其之上补「阈值变化要重算指标」。

## Impact

- 后端：`backend/app/offline/metrics.py`、`backend/app/models/model_run.py`、新增 `backend/app/services/metric_recompute.py`、`backend/app/api/v1/endpoints/models.py`、`backend/app/api/v1/endpoints/repositories.py`、`backend/app/services/training_batches.py`、新增 `backend/alembic/versions/0020_model_metric_threshold.py` 及相关测试。
- 前端：`frontend/src/api/models.ts`、`frontend/src/pages/EvaluationPage.tsx`、`frontend/src/pages/DemoEvaluationPage.tsx`（演示数据补字段）及对应测试。
- **BREAKING**：`GET /models` 响应新增 `recall` 与 `threshold`，前端类型同步；`PUT /repositories/{id}/threshold` 响应新增 `metrics_recomputed`。
- 不改变：AUC、Recall@20%LOC、Popt 的计算口径与存储；风险列表的判定逻辑。
