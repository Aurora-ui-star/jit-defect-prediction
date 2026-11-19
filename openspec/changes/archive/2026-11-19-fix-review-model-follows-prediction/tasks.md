## 1. 模型解析

- [x] 1.1 `resolve_review_model` 改为优先返回「该仓库最近一次预测所用模型」，`scope` 按模型归属给出 `repo` / `cross` / `global`
- [x] 1.2 没有任何预测时回退到本仓库生效模型，再回退到全局生效模型，仍为空返回 `None`
- [x] 1.3 保持 `ResolvedModel.source_repository_id` 与 `model_scope` 的既有约定，列表 / 详情 / 趋势 / 分布 / 导出六处调用无需改动

## 2. 测试

- [x] 2.1 `backend/tests/test_service_prediction.py`：未生效模型的预测照样展示；多模型预测时跟随最新 `predicted_at`
- [x] 2.2 `backend/tests/test_api_predictions.py`：未生效但已预测的模型返回 200 且 `model_run_id` 为该模型
- [x] 2.3 `backend/tests/test_api_risk_distribution.py`、`test_api_risk_export.py`：同样改为可用的正向断言，导出头 `X-Model-Scope` 为 `global`
- [x] 2.4 `backend/tests/test_api_trend_granularity.py`：趋势的高风险计数与 `model_run_id` 跟随最近一次预测的模型
- [x] 2.5 回归全量 `pytest`、`ruff check`、`ruff format --check`

## 3. 前端

- [x] 3.1 `frontend/src/pages/PredictPage.tsx` 增加说明「发起预测后，风险列表将展示该模型的结果」，并补测试
- [x] 3.2 `npx vitest run`、`npx eslint .`、`npm run build` 全绿
