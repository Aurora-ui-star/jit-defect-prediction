# 让风险列表跟随用户最近一次预测所用的模型

## Why

用户在预测页选了某个模型、点「发起预测」并跑到 100% 之后，风险列表显示的仍是本仓库的生效模型，
和刚刚选择的模型对不上：

- 预测页对 `repository 2` 用 `cnn-2-1` 生成 2670 条预测，风险列表徽标依旧显示 `xgboost-2-8`；
- 原因是 `resolve_review_model` 的优先级是「本仓库生效模型优先」，预测页的选择只在写预测时生效，
  展示时被生效模型盖住；
- 用户的理解是「我选了 A 跑完预测，列表就该是 A 的结果」，当前行为直接违背这一预期，
  也让「跨仓库模型 / 全局模型」的预测结果几乎看不到。

## What Changes

- `resolve_review_model` 改为**跟随最近一次预测所用的模型**：同一仓库有多个模型的预测时，
  取 `predicted_at` 最新的那个模型（并列时按 AUC、再按 id 兜底），并据此给出 `model_scope`；
- 没有任何预测时仍回退到本仓库生效模型 / 全局生效模型，保留「有模型但尚未预测」与
  「完全没有模型」两种未就绪语义；
- 预测页在「发起预测」按钮旁说明：预测完成后风险列表将展示该模型的结果；
- 仅在下拉框切换选择、没有点「发起预测」时，风险列表不变（沿用既有「选择与生效分离」约束）。

## Capabilities

### Modified Capabilities

- `prediction-explanation`: 「预测结果与模型的对应关系」的「模型切换后的预测查询」改为按最近一次预测取模型；
- `web-console`: 「跨页面模型选择」补充「发起预测后列表跟随该模型，仅切换选择不改变列表」。

## Impact

- 后端：`backend/app/services/prediction.py` 的 `resolve_review_model`（列表、提交详情、趋势、模块分布、
  导出、仓库详情的高风险计数全部经由它，改一处即可一致）；
- 测试：`backend/tests/test_service_prediction.py`、`test_api_predictions.py`、
  `test_api_risk_distribution.py`、`test_api_risk_export.py` 中「未生效模型即未就绪」的用例改为新语义；
- 前端：`frontend/src/pages/PredictPage.tsx` 增加一句结果说明，不改变交互流程；
- 无数据库迁移：不新增列，复用既有 `prediction.predicted_at`。
