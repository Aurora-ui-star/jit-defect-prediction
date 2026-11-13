## 1. 后端判定与配置

- [x] 1.1 `backend/app/core/config.py`：`risk_threshold_high` / `risk_threshold_medium` 合并为 `defect_threshold: float = 0.5`（env `JIT_DEFECT_THRESHOLD`）
- [x] 1.2 `backend/app/models/prediction.py`：`classify_risk(probability, threshold=0.5)` 只返回 HIGH / LOW，边界归入 HIGH
- [x] 1.3 `backend/app/services/thresholds.py`：`thresholds_for()` 改为返回单值，`regrade_repository_predictions()` 按单阈值重算
- [x] 1.4 `backend/app/offline/inference.py`：预测写库时传入仓库生效阈值

## 2. 数据模型与迁移

- [x] 2.1 `backend/app/models/repository.py`：删除 `threshold_high` / `threshold_medium`，新增 `defect_threshold`
- [x] 2.2 新增 `backend/alembic/versions/0018_defect_threshold.py`：加列 → `defect_threshold = threshold_high` 回填 → `batch_alter_table` 删除两列；`downgrade` 反向重建
- [x] 2.3 迁移内按仓库阈值重分级存量预测（≥ 阈值 → `HIGH`，否则 `LOW`），确保升级后不再存在 `MEDIUM` 的提交级预测

## 3. API 契约

- [x] 3.1 `GET /repositories/{id}` 返回 `threshold`（仓库值或全局默认 0.5），不再返回 `threshold_high` / `threshold_medium`
- [x] 3.2 `PUT /repositories/{id}/threshold` 请求体改为 `{ "threshold": float }`，校验 `0 < threshold < 1`，越界返回 THRESHOLD_INVALID
- [x] 3.3 全仓检索 `risk_threshold_high` / `threshold_medium` 残留引用（含 debug、评估、脚本）并同步

## 4. 前端口径

- [x] 4.1 `frontend/src/utils/risk.ts`、`frontend/src/utils/riskList.ts`：`DEFECT_THRESHOLD = 0.5`、标签「有缺陷 / 无缺陷」、筛选只剩两项
- [x] 4.2 `frontend/src/pages/RiskListPage.tsx`：筛选与当前页统计改为「有缺陷 / 无缺陷」，删除「高风险 ≥70%」等三档文案，改为「阈值 0.5：≥0.5 判为有缺陷」
- [x] 4.3 `frontend/src/pages/CommitDetailPage.tsx`、`frontend/src/pages/DashboardPage.tsx`：等级文案与配色改为二分类
- [x] 4.4 `frontend/src/pages/EvaluationPage.tsx`：阈值编辑器改为单值输入（0.01–0.99，步长 0.01），保存走新契约
- [x] 4.5 `frontend/src/state/consoleState.ts`、`frontend/src/demo/mockConsoleData.ts`：`level` 参数与演示数据只保留 HIGH / LOW

## 5. 测试

- [x] 5.1 更新受影响的后端单测（`test_schema_constraints`、`test_api_thresholds`、`test_offline_inference`、`test_api_predictions`、`test_api_repositories` 等），新增 0.5 边界与阈值越界用例
- [x] 5.2 更新受影响的前端测试（`risk.test.ts`、`riskList.test.ts`、`RiskListPage.test.tsx`、`CommitDetailPage.test.tsx`、`EvaluationPage.test.tsx`、`ProbabilityBar.test.tsx`）

## 6. 验证

- [x] 6.1 验证 1.2：`classify_risk(0.5) == HIGH`、`classify_risk(0.4999) == LOW`
- [x] 6.2 验证 2.3：`alembic upgrade head` 后 `SELECT risk_level FROM prediction` 只出现 HIGH / LOW，且 `alembic heads` 只有一个 head
- [x] 6.3 验证 3.2：阈值 0、1、-0.1 均返回 THRESHOLD_INVALID，0.5 返回 200 并重分级
- [x] 6.4 后端 `pytest`、`ruff check`、`ruff format --check` 全绿
- [x] 6.5 前端 `npx vitest run`、`npm run lint`、`npm run build` 全绿
- [x] 6.6 手工验证：把某仓库阈值从 0.5 改为 0.8，风险列表中 0.5–0.8 的提交从「有缺陷」变为「无缺陷」，总数同步变化
