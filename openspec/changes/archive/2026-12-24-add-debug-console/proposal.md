## Why

答辩前需要一个**临时**界面回答两个问题：

1. 深层语义特征（CodeBERT 768 维）是否真的进入了模型，加入后指标有没有变化；
2. 8 个候选模型各自的训练指标是多少、哪个被登记为生效模型。

正式产品的 API 清单（《产品设计文档》4.3）里没有这类接口，也不需要长期保留，因此本变更**不进入正式规格**（`skip_specs: true`），测试完成后整块删除。

## What Changes

- 新增临时接口 `GET /api/v1/debug/overview?repository_id=`：返回特征集统计、标签分布、模型指标、预测分布，以及「14 维 vs 14 维 + 语义」的逻辑回归消融对比；
- 新增临时前端页 `?view=debug&repoId=N`：以卡片 + 表格呈现上述数据。

## Impact

- 新增：`backend/app/api/v1/endpoints/debug.py`、`frontend/src/pages/DebugPage.tsx`；
- 改动：`backend/app/api/v1/router.py`（挂载 1 行）、`frontend/src/App.tsx`（视图分支）、`frontend/src/components/AppLayout.tsx`（`PageKey` 加 `"debug"`）；
- 依赖：`scikit-learn`（已在技术栈内）；
- 数据：只读，不写库、不加表、不加迁移。
