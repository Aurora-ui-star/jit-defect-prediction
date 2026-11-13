## 1. 后端：指标与模型记录

- [x] 1.1 `backend/app/offline/metrics.py` 的 `EffortUnawareMetrics` 增加 `recall` 字段，`effort_unaware_metrics` 返回该值
- [x] 1.2 `backend/app/models/model_run.py` 增加 `recall` 与 `threshold` 两列
- [x] 1.3 新增迁移 `backend/alembic/versions/0020_model_metric_threshold.py`（`down_revision = "0019_cleaning_normalization"`），为 `model_run` 加两列
- [x] 1.4 `backend/app/services/training_batches.py:_execute` 落 `run.recall`、`run.threshold = 0.5`，并把测试集 `labels` / `scores`（6 位小数）写入 `run.config["evaluation_sample"]`、`config["metrics_source"] = "test_split"`（每个模型独立 dict，不共享）
- [x] 1.5 `backend/app/services/training_batches.py` 增加 `public_config(config)`（剔除 `evaluation_sample`），训练批次详情接口改用它
- [x] 1.6 `backend/app/offline/pipeline.py` 与 `backend/app/services/global_model.py` 的训练路径同样落 `recall` / `threshold` / 测试集快照

## 2. 后端：按阈值重算

- [x] 2.1 新增 `backend/app/services/metric_recompute.py`：`recompute_threshold_metrics(session, repository, threshold) -> int`，优先用 `config["evaluation_sample"]`，否则回退到该模型在该仓库的已标注预测，并写 `config["metrics_source"]`
- [x] 2.2 `backend/app/api/v1/endpoints/repositories.py` 的 `PUT /repositories/{id}/threshold`：重分级后调用重算，响应增加 `metrics_recomputed`
- [x] 2.3 测试：`backend/tests/test_metric_recompute.py` 覆盖快照重算、抬高阈值后召回/精确率变化、回退路径、无预测返回 0、阈值写入模型记录、AUC 不变、跨仓库模型不计入
- [x] 2.4 测试：`backend/tests/test_api_training.py` 覆盖「训练后改阈值 → 指标按快照重算」

## 3. 后端：模型查询接口

- [x] 3.1 `backend/app/api/v1/endpoints/models.py` 的 `METRIC_KEYS` 增加 `"recall"`，`_model_payload` 增加 `threshold` 字段
- [x] 3.2 测试：`backend/tests/test_api_models.py` 覆盖 `metrics=recall` 过滤、`threshold` 返回、旧模型两字段为 null、非法指标名仍报 `INVALID_METRIC`

## 4. 前端：评估页

- [x] 4.1 `frontend/src/api/models.ts`：`ModelRun` 增加 `recall`、`threshold`，`MetricKey` 与 `ALL_METRIC_KEYS` 增加 `recall`；`frontend/src/api/repositories.ts` 的 `updateThreshold` 返回 `metrics_recomputed`
- [x] 4.2 `frontend/src/pages/EvaluationPage.tsx`：指标可勾选（默认全选，勾选变化按 `?metrics=` 重新查询）、新增「评估阈值」列、模型列表纳入全局模型并标注来源、文案去掉「尚未接入前端」
- [x] 4.3 `frontend/src/pages/DemoEvaluationPage.tsx` 演示数据补 `recall`（`frontend/src/demo/mockConsoleData.ts` 的演示模型补 `recall` / `threshold`）
- [x] 4.4 前端测试：`frontend/src/pages/EvaluationPage.test.tsx` 覆盖来源标签、取消勾选后按 `metrics=` 查询并少一列、评估阈值列、保存阈值后提示重算模型数

## 5. 门禁与文档

- [x] 5.1 后端 `pytest`、`ruff check`、`ruff format --check` 全绿
- [x] 5.2 前端 `vitest`、`eslint`、`build` 全绿
- [x] 5.3 `openspec validate recompute-metrics-by-threshold --strict` 通过
