# 任务：用公开数据集独立训练模型

## 1. 数据集加载器支持特征与时间

- [x] 1.1 `backend/app/offline/datasets.py`：`CsvLayout` 增加 `feature_columns`、`date_column`；`DatasetSample` 增加 `committed_at`、`features`
- [x] 1.2 同文件解析特征列为浮点数、解析提交时间为 `datetime`（`parse_commit_date` 支持 5 种日期格式），缺失或非法时跳过该维
- [x] 1.3 `backend/app/offline/builtin_datasets.py`：新增 `KAMEI_FEATURE_COLUMNS` 与带 14 维特征、`committed_at` 的 `KAMEI_LAYOUT`
- [x] 1.4 重新生成 `datasets/kamei2013_jit.csv`，列含 `commit_hash,is_buggy,committed_at` 与 14 个特征列（227,417 行）

## 2. 数据集训练服务

- [x] 2.1 新增 `backend/app/services/dataset_model.py`：`start_dataset_training(session, payload)`，校验数据集存在、样本含特征与时间、模型属于经典 4 种
- [x] 2.2 后台线程训练：时间切分 → 训练集拟合 min-max → `train_all` → 测试集指标 → 落 `test_scores` → 保存模型产物
- [x] 2.3 `backend/app/core/errors.py` 新增 `DATASET_FEATURES_MISSING`（422）
- [x] 2.4 `backend/app/api/v1/endpoints/models.py` 新增 `POST /models/dataset`，返回 `batch_id`

## 3. 移除「上传数据集作训练标签」

- [x] 3.1 `backend/app/services/training_batches.py` 删除 `dataset_id` 取交集分支与 `uploaded_matched`
- [x] 3.2 `backend/app/api/v1/endpoints/training.py` 删除 `TrainRequest.dataset_id`
- [x] 3.3 删除 `backend/tests/test_api_training.py` 中与 `dataset_id` 相关的 3 个用例

## 4. 前端

- [x] 4.1 `frontend/src/pages/TrainingPage.tsx` 删除「样本标签来源」整块（单选、数据集下拉、匹配条数、相关状态与文案）
- [x] 4.2 同文件新增「公开数据集训练」卡片：数据集下拉 + 训练数据集模型 + 批次进度（复用既有批次轮询）
- [x] 4.3 `frontend/src/api/training.ts` 新增 `trainDatasetModel` 与 `DatasetTrainRequest`，删除 `dataset_id` / `uploaded_matched`
- [x] 4.4 `frontend/src/styles/pages.css` 删除 `.label-source-block` / `.label-source-detail`，新增 `.dataset-training-*` 样式
- [x] 4.5 `frontend/src/pages/TrainingPage.test.tsx` 删除标签来源用例，新增数据集训练用例（3 例）

## 5. 规范与校验

- [x] 5.1 删除 `openspec/changes/wire-dataset-labels-into-training/` 的 `specs/web-console` delta，该 change 只保留 `GET /datasets`
- [x] 5.2 `openspec validate add-dataset-model-training --strict` 通过
- [x] 5.3 `ruff check` / `ruff format --check` 通过
- [x] 5.4 相关后端用例通过（`test_api_training.py`、`test_api_models.py`、`test_api_datasets.py`、`test_offline_datasets.py` 共 40 例）
- [x] 5.5 相关前端用例通过（`TrainingPage.test.tsx` 16 例）、`tsc -b` 无错误
