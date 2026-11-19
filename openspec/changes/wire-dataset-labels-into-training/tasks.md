## 1. 接口与类型

- [x] 1.0 后端 `GET /datasets`：`backend/app/api/v1/endpoints/datasets.py` 新列表路由，按 `imported_at` 倒序返回 `{total, items}`；`backend/tests/test_api_datasets.py` 补正常、空列表、倒序用例
- [x] 1.1 `frontend/src/api/datasets.ts`：新增 `fetchDatasets()`（`GET /datasets`），返回 `id`、`dataset_key`、`name`、`sample_count`、`imported_at`

## 2. 验证

- [x] 2.1 `pytest tests/test_api_datasets.py` 通过
- [x] 2.2 `openspec validate wire-dataset-labels-into-training --strict` 通过
