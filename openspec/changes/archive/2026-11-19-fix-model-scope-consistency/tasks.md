## 1. 统一模型解析

- [x] 1.1 `backend/app/services/prediction.py`：新增 `resolve_review_model(session, repository_id) -> ResolvedModel(model, scope)`，实现「仓库生效模型 → 该仓库已有预测中 AUC 最优 → 全局兜底」三级规则，去掉按模型名过滤
- [x] 1.2 `list_risk_predictions()` 与 `get_commit_detail()` 改用它，`model_scope` 支持 `repo` / `cross` / `global`
- [x] 1.3 响应补充 `model_source_repository_id`（模型归属仓库）

## 2. 看板与导出统一口径

- [x] 2.1 `backend/app/services/trend.py`：`_high_risk_commit_ids()` 改用 `resolve_review_model`，移除 `ModelRunRepo.get_active()`
- [x] 2.2 `backend/app/services/module_distribution.py`：同上
- [x] 2.3 `backend/app/services/risk_export.py`：同上
- [x] 2.4 `backend/app/api/v1/endpoints/repositories.py`：仓库详情的高风险计数带 `model_run_id`，与列表一致
- [x] 2.5 趋势、模块分布、导出响应补 `model_scope`

## 3. 全局训练不再清空仓库生效状态

- [x] 3.1 `backend/app/services/global_model.py`：`update(ModelRun).values(is_active=False)` 加 `where(ModelRun.repository_id.is_(None))`
- [x] 3.2 核对 `PUT /models/{id}/activate` 仍保证「每个仓库至多一个生效模型」，新增/回归用例

## 4. 前端来源标注

- [x] 4.1 `frontend/src/api/types.ts`、`frontend/src/api/predictions.ts`：补 `model_scope` / `model_source_repository_id`
- [x] 4.2 `frontend/src/pages/RiskListPage.tsx`：头部显示「本仓库模型 / 跨仓库模型 · 仓库 #A / 全局模型」
- [x] 4.3 `frontend/src/pages/DashboardPage.tsx`：趋势与模块分布展示同一来源标签

## 5. 测试

- [x] 5.1 新增后端用例：跨仓库预测后目标仓库列表可见、四个入口取到同一模型、全局训练后仓库模型仍生效
- [x] 5.2 更新既有断言 `model_scope == "repo"` 的用例（跨仓库场景应为 `cross`）
- [x] 5.3 前端新增来源标签渲染用例

## 6. 验证

- [x] 6.1 验证 1.1：仓库 B 仅有 A 模型预测时，列表、详情、趋势、分布、导出返回同一 `model_run_id` 且 `model_scope == "cross"`
- [x] 6.2 验证 3.1：训练全局模型后，仓库 B 的生效模型与列表使用的模型不变
- [x] 6.3 后端 `pytest`、`ruff check`、`ruff format --check` 全绿
- [x] 6.4 前端 `npx vitest run`、`npm run lint`、`npm run build` 全绿
- [x] 6.5 手工验证：仓库详情卡片的高风险数与风险列表「有缺陷」总数一致
