## 1. 后端：归一化工具与清洗步骤

- [x] 1.1 新增 `backend/app/offline/normalization.py`：`fit_bounds(feature_names, features) -> Bounds`、`scale_rows(feature_names, features, bounds) -> list[list[float]]`、`bounds_to_config` / `bounds_from_config(config) -> Bounds | None`、`scale_for_model`、`describe`；区间退化时缩放到 0
- [x] 1.2 `backend/app/services/cleaning.py` 的 `CLEANING_STEPS` 增加 `"normalize"`，执行顺序固定为去重 → 缺失 → 冲突 → 归一化
- [x] 1.3 `backend/app/services/cleaning.py` 实现冲突检测 `label_conflicts(session, repository) -> dict[str, list[bool]]`：以 `commit_hash` 汇集 SZZ 标签与上传数据集标签，标签集合大小 > 1 为冲突；`resolve_inconsistent` 把冲突样本置 `is_excluded`，冲突数随 `before` / `after` 写入清洗记录
- [x] 1.4 `compute_stats` 的 `inconsistent` 改为真实冲突计数（不再硬编码 0）
- [x] 1.5 `normalize` 步骤计算每一维 min-max 区间与归一化前后的均值/标准差，写入 `cleaning_run.normalization`（含 `method`、`scope`、`samples` 与 `features`）
- [x] 1.6 `backend/app/api/v1/endpoints/samples.py` 的 `POST /repositories/{id}/clean` 响应增加 `normalization` 字段

## 2. 后端：数据库迁移

- [x] 2.1 新增 `backend/alembic/versions/0019_cleaning_normalization.py`（`down_revision = "0018_defect_threshold"`），为 `cleaning_run` 增加 `normalization`（JSON，nullable）
- [x] 2.2 `backend/app/models/cleaning_run.py` 增加 `normalization: Mapped[dict[str, Any] | None]`
- [x] 2.3 实测 `alembic upgrade head` 与 `alembic downgrade -1`，`alembic heads` 只有一个 head（0020）

## 3. 后端：训练与推理接入归一化

- [x] 3.1 `backend/app/services/training_batches.py:_prepare` 在切分后只用训练集拟合区间，同时变换训练集与测试集，并把区间写入 `config["normalization"]`
- [x] 3.2 `backend/app/offline/pipeline.py` 的 `_predicting` 打分前按模型 config 的区间变换特征；旧模型无该键时不变换
- [x] 3.3 `backend/app/services/prediction_run.py` 与 `backend/app/services/global_model.py` 同样按模型 config 变换特征 / 训练集拟合
- [x] 3.4 测试：`backend/tests/test_offline_normalization.py` 覆盖拟合并变换、区间退化、缺维补零、配置往返、旧模型不变换、前后统计
- [x] 3.5 测试：`backend/tests/test_api_cleaning.py` 覆盖冲突检测与排除、冲突计数、归一化统计落库、未勾选时不记录
- [x] 3.6 测试：`backend/tests/test_api_training.py` 断言训练批次记录 `normalization`（`fit = train_split`）与 14 维区间

## 4. 前端：数据集页

- [x] 4.1 `frontend/src/api/samples.ts`：`CleaningStep` 增加 `"normalize"`，`CleaningResult` 增加 `normalization` 结构，`before` / `after` 增加可选 `inconsistent`
- [x] 4.2 `frontend/src/pages/DatasetPage.tsx` 清洗选项增加「归一化处理」，提示写明 min-max 与作用范围
- [x] 4.3 清洗结果增加归一化统计区块（每一维的区间、均值/标准差前后对比），未勾选归一化时不渲染；并展示冲突标注前后计数
- [x] 4.4 `frontend/src/styles/pages.css` 补归一化区块与冲突提示样式
- [x] 4.5 前端测试：`frontend/src/pages/DatasetPage.test.tsx` 覆盖四个清洗选项可见、勾选后展示前后统计与冲突计数

## 5. 门禁与文档

- [x] 5.1 后端 `pytest`、`ruff check`、`ruff format --check` 全绿
- [x] 5.2 前端 `vitest`、`eslint`、`build` 全绿
- [x] 5.3 `openspec validate complete-preprocessing-pipeline --strict` 通过
