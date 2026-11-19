## Why

风险列表、提交详情、趋势看板、模块分布与 CSV 导出各自用一套规则挑选「当前展示哪个模型」，结果互相矛盾：

1. 用 A 仓库模型预测 B 仓库后（跨仓库预测），B 仓库的风险列表与详情**看不到**这批预测——`backend/app/services/prediction.py:61-89` 只认 `ModelRun.repository_id == 目标仓库` 或名字里带目标仓库 ID 的模型，跨仓库模型被过滤掉，预测写进了库却查不出来。
2. 训练全局模型时 `backend/app/services/global_model.py:145` 执行 `update(ModelRun).values(is_active=False)`，把**所有**仓库模型的生效状态一并清零；而趋势 `backend/app/services/trend.py:99-117`、模块分布 `backend/app/services/module_distribution.py:48-61`、导出 `backend/app/services/risk_export.py:48-69` 读的是「生效模型」，风险列表读的是「本仓库最优模型」——一次全局训练之后，同一个仓库的列表与看板给出的高风险数量对不上。

## What Changes

- 新增唯一的模型解析入口 `resolve_review_model(session, repository_id)`，按固定优先级选模型：
  1. 该仓库显式生效（`is_active`）且已产出该仓库预测的模型；
  2. 该仓库已有预测中 AUC 最优的模型（**不限制模型归属仓库**，因此跨仓库预测可见）；
  3. 全局生效模型（兜底，且此时该仓库无预测 → PREDICTION_NOT_READY）。
- 风险列表、提交详情、趋势、模块分布、CSV 导出、仓库详情的高风险计数全部改用该入口，保证同一仓库在所有页面看的是同一批预测。
- `model_scope` 取值细化为 `repo` / `cross` / `global`：模型归属其他仓库时为 `cross`；趋势、模块分布、导出响应也返回 `model_scope`，工作台据此标注来源。
- 全局模型训练只重置**全局模型**的 `is_active`，不再改动仓库级模型的生效状态。
- 模型切换（`PUT /models/{id}/activate`）语义不变，但生效模型必须真的产出了目标仓库的预测才会被选中，否则回落到第 2 条规则。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `cross-repo-prediction`: 跨仓库预测结果必须在目标仓库的风险列表、详情与看板中可见，并标注 `model_scope=cross`。
- `global-model`: 全局训练不得改变仓库级模型生效状态；全局模型仅在仓库无任何预测时兜底。
- `web-console`: 风险列表、趋势、模块分布、导出使用同一模型口径，并展示模型来源。

## Impact

- 后端：`backend/app/services/prediction.py`（新增 `resolve_review_model`、`list_risk_predictions` / `get_commit_detail` 改用它）、`backend/app/services/trend.py`、`backend/app/services/module_distribution.py`、`backend/app/services/risk_export.py`、`backend/app/services/global_model.py`、`backend/app/api/v1/endpoints/repositories.py`、`backend/app/api/v1/endpoints/predictions.py`（响应新增 `model_scope`）；相关单测。
- 前端：`frontend/src/pages/RiskListPage.tsx`、`frontend/src/pages/DashboardPage.tsx`、`frontend/src/api/types.ts` 中的来源标注文案；测试同步。
- 不改变：预测写入、训练流程与模型产物格式。
