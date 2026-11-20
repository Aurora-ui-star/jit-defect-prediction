## 1. 后端：归一化工具与训练/推理接入

- [x] 1.1 新增 `backend/app/offline/normalization.py`：`fit_bounds(feature_names, features) -> Bounds`、`scale_rows(feature_names, features, bounds) -> list[list[float]]`、`bounds_to_config` / `bounds_from_config(config) -> Bounds | None`、`scale_for_model`；区间退化时缩放到 0
- [x] 1.2 `backend/app/services/training_batches.py:_prepare` 在切分后只用训练集拟合区间，同时变换训练集与测试集，并把区间写入 `config["normalization"]`
- [x] 1.3 `backend/app/offline/pipeline.py` 的 `_predicting` 打分前按模型 config 的区间变换特征；旧模型无该键时不变换
- [x] 1.4 `backend/app/services/prediction_run.py` 与 `backend/app/services/global_model.py` 同样按模型 config 变换特征 / 训练集拟合
- [x] 1.5 训练批次明细展示本次拟合的区间与切分信息（`config["normalization"]`、`config["split"]`）

## 2. 后端：冲突标注真正生效

- [x] 2.1 `backend/app/services/cleaning.py` 实现不一致检测 `label_conflicts(session, repository) -> dict[tuple, list[bool]]`：以 14 维特征元组为键，已标注且特征完整的样本里同一组特征出现两种标签即为标签噪声
- [x] 2.2 `resolve_inconsistent` 把冲突样本置 `is_excluded`，冲突数随 `before` / `after` 写入清洗记录
- [x] 2.3 `compute_stats` 的 `inconsistent` 改为真实冲突计数（不再硬编码 0）

## 3. 后端：移除清洗页的归一化步骤

- [x] 3.1 `backend/app/services/cleaning.py` 的 `CLEANING_STEPS` 收敛为三项（`dedupe`、`drop_missing`、`resolve_inconsistent`），删除归一化分支与 `describe` / `fit_bounds` 依赖
- [x] 3.2 `backend/app/models/cleaning_run.py` 删除 `normalization` 列；`POST /repositories/{id}/clean` 响应不再返回该字段
- [x] 3.3 新增迁移 `backend/alembic/versions/0023_drop_cleaning_normalization.py`，`down_revision = "0022_dataset_sample_features"`，用 `batch_alter_table` 删列（downgrade 加回）
- [x] 3.4 `alembic heads` 只有一个 head，`upgrade head` / `downgrade -1` 双向实测通过

## 4. 前端：数据集页

- [x] 4.1 `frontend/src/api/samples.ts`：`CleaningStep` 去掉 `"normalize"`，删除 `FeatureNormalization` / `CleaningNormalization` 与 `CleaningResult.normalization`，`before` / `after` 保留可选 `inconsistent`
- [x] 4.2 `frontend/src/pages/DatasetPage.tsx` 清洗选项恢复三项，删除归一化统计表格
- [x] 4.3 `frontend/src/styles/pages.css` 删除 `.cleaning-normalization*` 样式，保留 `.cleaning-conflicts`
- [x] 4.4 前端测试：`frontend/src/pages/DatasetPage.test.tsx` 覆盖三项清洗选项可见、清洗结果展示冲突标注前后计数与实际执行步骤

## 5. 测试与门禁

- [x] 5.1 测试：`backend/tests/test_offline_normalization.py` 覆盖拟合并变换、区间退化、缺维补零、配置往返、旧模型不变换
- [x] 5.2 测试：`backend/tests/test_api_cleaning.py` 覆盖冲突检测与排除、冲突计数；删除归一化统计用例
- [x] 5.3 测试：`backend/tests/test_api_training.py` 断言训练批次记录 `normalization`（`fit = train_split`）与 14 维区间
- [x] 5.4 后端 `pytest`（相关文件）、`ruff check`、`ruff format --check` 全绿
- [x] 5.5 前端 `vitest`（`DatasetPage.test.tsx`）、`eslint`、`tsc -b` 全绿
- [x] 5.6 `openspec validate complete-preprocessing-pipeline --strict` 通过
