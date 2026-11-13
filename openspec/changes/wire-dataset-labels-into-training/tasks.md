## 1. 接口与类型

- [x] 1.0 后端 `GET /datasets`：`backend/app/api/v1/endpoints/datasets.py` 新列表路由，按 `imported_at` 倒序返回 `{total, items}`；`backend/tests/` 补正常与空列表用例
- [x] 1.1 `frontend/src/api/training.ts`：`TrainRequest` 增 `dataset_id?: number`，`TrainingConfig` 增 `dataset_id?: number | null`、`uploaded_matched?: number`
- [x] 1.2 `frontend/src/api/datasets.ts`：新增 `fetchDatasets()`（`GET /datasets`），返回 `id`、`name`、`sample_count`、`imported_at`

## 2. 训练页交互

- [x] 2.1 `frontend/src/pages/TrainingPage.tsx`：新增「样本标签来源」单选（仓库 SZZ 标签 / 上传数据集），选择后展开数据集下拉
- [x] 2.2 未选择具体数据集时禁用提交；数据集为空时展示「前往数据集页上传 CSV」入口
- [x] 2.3 提交训练时按模式透传 `dataset_id`，并在批次卡片展示「标签来源：<数据集名>，匹配 N 条」
- [x] 2.4 数据集与本仓库无匹配样本时，展示后端 `INSUFFICIENT_LABELED_SAMPLES` 的 message，不展示伪造进度

## 3. 测试

- [x] 3.1 新增用例：默认模式不带 `dataset_id`；选择数据集后请求体含 `dataset_id`
- [x] 3.2 新增用例：数据集为空时提交按钮禁用且出现上传引导
- [x] 3.3 新增用例：批次返回 `uploaded_matched` 时页面显示匹配条数

## 4. 验证

- [x] 4.1 验证 2.3：选择数据集训练，请求体出现 `dataset_id`，批次 `config.uploaded_matched` 与页面显示一致
- [x] 4.2 验证 2.4：用与本仓库无交集的 CSV 训练，页面显示「上传数据集里没有与本仓库特征匹配且已标注的提交」
- [x] 4.3 前端 `npx vitest run`、`npm run lint`、`npm run build` 全绿
- [x] 4.4 后端 `pytest` 回归全绿（含新增的 `GET /datasets` 用例）
