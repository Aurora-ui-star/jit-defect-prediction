## Why

后端早已支持「用上传数据集的标签训练」（`backend/app/services/training_batches.py:246-275` 读取 `dataset_id`、按提交哈希匹配本仓库特征并记录 `uploaded_matched`），但工作台的训练表单没有任何入口，用户上传 CSV 后无法把它用于训练——九宫格里的「数据收集 → 模型训练」链路在界面上是断的。

## What Changes

- 训练表单新增「样本标签来源」：默认「仓库 SZZ 标签」，可切换为某个已上传数据集；切换后展示该数据集的样本数与说明（只有提交哈希能在本仓库特征中找到的样本参与训练）。
- `POST /repositories/{id}/train` 的请求体按后端既有契约透传 `dataset_id`；训练批次返回的 `config.dataset_id` 与 `config.uploaded_matched` 在页面上展示为「匹配 N 条」。
- 数据集列表为空时给出「先到数据集页上传 CSV」的可行动引导，不发起带空 `dataset_id` 的请求。
- 上传数据集导致样本不足时，页面直接展示后端 `INSUFFICIENT_LABELED_SAMPLES` 的可读原因。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `web-console`: 训练页必须提供样本标签来源选择，并展示匹配条数与失败原因。
- `dataset-upload`: 新增「数据集列表查询」，训练页据此列出可选数据集。

## Impact

- 前端：`frontend/src/api/training.ts`（`TrainRequest.dataset_id`、`TrainingConfig.dataset_id` / `uploaded_matched`）、`frontend/src/pages/TrainingPage.tsx`、`frontend/src/api/datasets.ts`（数据集列表查询）、对应测试。
- 后端：新增 `GET /datasets` 列表路由（`backend/app/api/v1/endpoints/datasets.py`）与测试；训练侧 `uploaded_matched` 已实现，只做核对。
- 不改变：预测链路；上传数据集本身不含特征值，因此不能直接用于预测。
