## Why

老师给出的验收口径是「阈值 0.5：≥0.5 判为有缺陷，<0.5 判为无缺陷」。当前系统是三档口径（HIGH ≥ 0.7、MEDIUM ≥ 0.3、LOW < 0.3），既与验收口径不一致，也在概率未校准的前提下产生大量「中风险」——评审员看完仍无法回答「这条提交到底有没有缺陷」。改为二分类后，风险列表直接给出可执行的通过与拦截结论。

## What Changes

- 判定口径由「HIGH ≥ 0.7 / MEDIUM ≥ 0.3 / LOW < 0.3」改为「≥ 缺陷阈值判为有缺陷（HIGH），否则无缺陷（LOW）」；预测结果不再产出 MEDIUM 等级。
- 缺陷阈值默认 0.5，可按仓库覆盖；仓库级配置由 `threshold_high` + `threshold_medium` 两列合并为单一 `defect_threshold`，全局配置由 `JIT_RISK_THRESHOLD_HIGH` / `JIT_RISK_THRESHOLD_MEDIUM` 改为 `JIT_DEFECT_THRESHOLD`。
- 迁移 `0018_defect_threshold` 新增列并按概率重分级存量预测（≥ 0.5 → HIGH，否则 LOW），同时清理旧的 MEDIUM 等级。
- **BREAKING**：`GET /repositories/{id}` 的 `threshold_high` / `threshold_medium` 合并为 `threshold`；`PUT /repositories/{id}/threshold` 请求体改为 `{ "threshold": 0.5 }`。系统无外部消费者，前端同步改造。
- 工作台文案与筛选由三档改为「有缺陷 / 无缺陷」两项；评估页的阈值编辑器改为单值输入（默认 0.5）；趋势、模块分布、导出的等级列同样只出现 HIGH / LOW。
- 阈值合法区间为 `0 < threshold < 1`，越界返回 THRESHOLD_INVALID。

## Capabilities

### New Capabilities

无。

### Modified Capabilities

- `risk-thresholds`: 仓库级阈值由 HIGH/MEDIUM 两级改为单一缺陷阈值，校验与重分级规则随之调整。
- `prediction-explanation`: 概率到风险等级的映射由三档改为按阈值的二分类判定。
- `web-console`: 风险筛选、风险语义文案、评估页阈值编辑由三档改为二分类。

## Impact

- 后端：`backend/app/core/config.py`、`backend/app/models/prediction.py`、`backend/app/models/repository.py`、`backend/app/services/thresholds.py`、`backend/app/offline/inference.py`、`backend/app/api/v1/endpoints/repositories.py`、`backend/app/api/v1/endpoints/predictions.py`（筛选枚举文案）、新增 `backend/alembic/versions/0018_defect_threshold.py`；相关单测与夹具。
- 前端：`frontend/src/utils/risk.ts`、`frontend/src/utils/riskList.ts`、`frontend/src/pages/RiskListPage.tsx`、`frontend/src/pages/CommitDetailPage.tsx`、`frontend/src/pages/EvaluationPage.tsx`、`frontend/src/state/consoleState.ts`、`frontend/src/demo/mockConsoleData.ts` 及对应测试。
- 不改变：代码行级可疑度（`backend/app/services/localization.py` 的 HIGH/MEDIUM/LOW）与模块占比配色，它们衡量的是行/模块的相对严重程度，不是提交级缺陷概率。
