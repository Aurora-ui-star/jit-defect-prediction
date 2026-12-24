## 1. 训练路径对齐（只存打分，不落指标）

- [x] 1.1 `backend/app/offline/pipeline.py` 的 `_training`：只写 `test_scores`（labels/scores/effort）、`evaluated_at=None`，不写 auc/f1/precision/mcc/popt/recall_at_20pct_loc；改用 `register_default_model`
- [x] 1.2 `backend/app/services/global_model.py`：训练不写指标、`evaluated_at=None`；用作用域感知的默认登记，不再全表清 `is_active`（不动数据集/仓库模型）
- [x] 1.3 `backend/app/services/dataset_model.py`：训练不写指标、`evaluated_at=None`，保留 `test_scores`
- [x] 1.4 `backend/app/offline/pipeline.py` 的 `_predicting`：模型选择改为 `active_local` → 本仓库生效模型 → 最近 `DONE` 本仓库模型（未评估也可）→ 全局模型；逐个校验产物文件存在，缺失则跳过并记录备注

## 2. 读时指标与评估口径

- [x] 2.1 `backend/app/services/model_metrics.py`：`evaluated_at` 为空时返回全空指标与 `threshold=None`；已评估时按当前阈值重算 F1/Precision/Recall/MCC；`threshold_for_run` 对全局/数据集模型取账号当前阈值
- [x] 2.2 `backend/app/services/model_evaluation.py`：MCC 按当前阈值计算落库；删除固定 0.5 的 `DEFAULT_THRESHOLD` 特例
- [x] 2.3 `backend/app/api/v1/endpoints/models.py`：`computed` 覆盖 `mcc`；更新全局训练 docstring 与注释（训练不再自动生效）

## 3. 测试

- [x] 3.1 更新 `backend/tests/test_api_global_model.py`、`test_offline_pipeline_training.py`：训练后指标为空、`evaluated_at` 为空、`test_scores` 保留、默认生效模型存在、数据集 `is_active` 不被清
- [x] 3.2 更新 `backend/tests/test_model_metrics.py`、`test_api_models.py`：未评估返回空指标、已评估按当前阈值重算 MCC、账号阈值覆盖全局/数据集
- [x] 3.3 新增离线预测选模型用例：仓库存在未评估的默认模型时不回退全局
- [x] 3.4 后端全量 `pytest` 与 `ruff check` / `ruff format --check` 通过

## 4. 验证与归档

- [x] 4.1 `openspec validate` 通过后按业务逻辑人工复查：训练（未评估）→ 评估 → 生效 → 预测 各路径一致
- [x] 4.2 勾选任务并归档 change
