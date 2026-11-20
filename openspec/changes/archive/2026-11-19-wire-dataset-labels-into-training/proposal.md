## Why

工作台需要列出已登记的数据集（标识、名称、样本数、登记时间），用户才能在选择数据集时看到有哪些可选。当前后端只有导入、上传、样本查询与删除四类接口，没有任何「列出数据集」的只读接口，前端只能靠猜 id 去查样本。

## What Changes

- 新增 `GET /datasets` 只读列表接口：按登记时间倒序返回 `{ total, items }`，每项含 `id`、`dataset_key`、`name`、`source_url`、`label_scheme`、`sample_count`、`quality_note`、`imported_at`，不分页。
- 前端新增 `fetchDatasets()` 对接该接口，供数据集相关页面列举数据集。

> 说明：原计划的「训练页用上传数据集标签」部分已由 `add-dataset-model-training` 取代（该能力整体移除），本变更只保留数据集列表查询。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `dataset-upload`: 新增「数据集列表查询」。

## Impact

- 后端：`backend/app/api/v1/endpoints/datasets.py` 新增列表路由与测试。
- 前端：`frontend/src/api/datasets.ts` 新增 `DatasetSummary` / `DatasetList` / `fetchDatasets()`。
- 不改变：上传、导入、样本查询、删除的既有行为。
