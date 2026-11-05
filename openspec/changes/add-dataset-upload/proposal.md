## Why

图 2 的「方案二：用户自己准备数据集」目前没有落地：数据集页只能导入内置公开数据集，用户手里已有的样本 CSV 无法进入系统，也就无法参与后续训练。

本变更先补齐「上传 → 解析 → 入库 → 质量结论 → 可查看」的闭环；「上传样本参与训练」依赖 A1 的独立训练入口，留到 A1 合并后接入。

## What Changes

- 新增 `dataset_sample` 表：`dataset_id`、`commit_hash`、`is_defect_introducing`（NULL 表示未标注）。
- 新增 `POST /datasets/upload`：接收 `text/csv` 两列文件，校验哈希与标签，去重后入库，写质量结论（行数 / 有效 / 无效 / 重复 / 正例 / 正例率）。
- 新增 `GET /datasets/{id}/samples`：分页查看上传样本。
- 新增错误码 `DATASET_UPLOAD_INVALID`(400)；无有效行时复用 `DATASET_QUALITY_CHECK_FAILED`(422)。

## Capabilities

### New Capabilities

- `dataset-upload`：CSV 样本上传、解析、质量结论与查询

### Modified Capabilities

- 无

## Impact

- 数据：新增 `dataset_sample` 表（迁移 0014）。
- 接口：新增 2 个接口，不改动既有导入接口。
- 前端：D8 数据集导入页可接上传入口；样本列表可复用现有分页组件。
- 未做：上传样本参与训练，等 A1 的训练批次接口提供「按样本集训练」后再接。
