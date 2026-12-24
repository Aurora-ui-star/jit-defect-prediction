## Why

仓库接入时勾选的特征集目前只约束训练与展示端的可选范围，分析管线仍然无条件计算 Kamei 14 维特征，并在 worker 默认配置下额外计算语义向量；重试/同步仓库还会把已有 `feature_sets` 覆盖成默认的 `kamei14`。这与「接入时选什么特征集，就只提取什么特征集」的业务口径相违背，也让数据集页固定展示 14 维、无法查看语义向量。现在必须把特征集选择贯穿到提取、存储、样本浏览、清洗与导出全链路，并修复特征集被覆盖的问题。

## What Changes

- 离线分析管线按仓库 `feature_sets` 决定提取哪些原子特征：仅 `kamei14` 时只算 14 维，仅 `semantic` 时只算 768 维语义向量，选择了组合特征集（或同时勾选多档）时按并集提取；未选择语义时不触发语义编码器；仓库需要语义但编码器不可用时必须以明确失败信息结束而不是静默降级。
- 特征存储、读取过滤、样本组装、清洗（去重/缺失/不一致标注）、统计与特征分布、样本导出按实际特征集处理，语义-only 仓库不再依赖 14 维列；语义向量可在数据集二维表中查看（表格展示语义向量列并提供完整 768 维查看入口），不再固定展示 14 维列。
- 修复 `POST /api/v1/repositories` 复用已有仓库时未传 `feature_sets` 就把原值覆盖成默认值的问题：未传时保留已有特征集；前端同步/重试请求不再丢失特征集。
- 仓库管理（已接入仓库列表）新增「特征集」列，展示该仓库接入时选择的特征集。
- 数据集页按当前仓库所选特征集展示样本、统计、清洗与分布；训练页、评估页、模型管理、预测页等其它页面同步适配特征集口径，后端校验训练请求的特征集必须属于该仓库已勾选的集合。
- 其它页面中依赖固定 14 维的展示、说明与测试文案同步修正为按特征集动态呈现。

## Capabilities

### New Capabilities

（无）

### Modified Capabilities

- `feature-engineering`: 14 维计算、语义特征提取、特征集标识、样本组装、样本集导出的行为改为按仓库勾选的特征集执行；语义特征不再与 14 维强绑定。
- `repository-analysis`: Git 仓库接入/重复接入时保留特征集配置的语义，新增仓库特征集配置要求（已选特征集决定分析提取范围）。
- `web-console`: 仓库列表新增特征集列，数据集页与相关页面按所选特征集展示（含语义向量查看、清洗/分布/导出的适配）。

## Impact

- 后端：`backend/app/offline/pipeline.py`、`worker.py`、`persist.py`、`semantic.py`，`backend/app/repositories/feature_vector.py`，`backend/app/services/cleaning.py`、`sample_browser.py`、`sample_export.py`、`training_batches.py`，`backend/app/api/v1/endpoints/repositories.py`、`samples.py`；可能新增轻量迁移或数据兼容处理（无需新增列）。
- 前端：`frontend/src/pages/DatasetPage.tsx`、`RepositoryListPage.tsx`、`components/RepositoryTable.tsx`、`components/RepositoryForm.tsx`、`components/FeatureColumns.tsx`、`api/samples.ts`、`utils/featureSet.ts`、`pages/TrainingPage.tsx`、`pages/EvaluationPage.tsx`、`pages/PredictPage.tsx` 等相关页面与测试。
- 兼容性：历史仓库与历史特征行继续可读；已有 `kamei14` 仓库行为不变；语义-only 仓库的新分析不写 14 维列；未传 `feature_sets` 的旧客户端复用仓库时不再覆盖配置。
